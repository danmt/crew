# 06: Data model

## Scope

This document defines the data behind Fleet World:

- the persisted **world document** (its JSON schema, versioning, storage, export and import, and the migrations from older saves);
- the **runtime entities** the world reads from the fleet (crews, members, host chairs, training queues, findings, needs);
- the **state machines** for buildings and droids as the world sees them, and the rules that derive building status;
- the **events** the world consumes and emits;
- which data in the prototype is **placeholder** and what MUST come from the live fleet.

How the world looks and behaves is in [02-world.md](02-world.md) (terrain, camera, builder, loader, persistence UI) and [03-buildings.md](03-buildings.md) (building types, animations, status visuals, construction, training, demolition). How the data is fetched from crew and how actions are sent back is in doc 09. Performance rules are in [07-performance.md](07-performance.md).

All line references point into `reference/fleet/index.html` (the built prototype, 2995 lines) unless another file is named. The prototype is a single page with every piece of state held in module-level variables. The implementation MUST NOT copy that structure. It SHOULD keep the *shapes* and *rules* described here, and source the fleet half from crew.

---

## 1. The three layers of state

Fleet World's state falls into three layers with different owners and lifetimes. An implementation MUST keep them apart.

```
 ┌──────────────────────────────────────────────────────────────────────┐
 │ 1. WORLD DOCUMENT (persisted, owned by the world)                    │
 │    which buildings stand where, construction progress, host staffing │
 │    (prototype only), planet seed and biome                           │
 │    -> localStorage "fleetworld.v1", platform db, export file          │
 ├──────────────────────────────────────────────────────────────────────┤
 │ 2. FLEET STATE (owned by crew, read live)                            │
 │    crews/rooms, members and their states, training queues, host       │
 │    chairs, findings, proposals, needs, activity, host capacity,       │
 │    policy, scheduler queue                                           │
 │    -> NEVER persisted by the world; the prototype simulates it        │
 ├──────────────────────────────────────────────────────────────────────┤
 │ 3. VIEW STATE (owned by the page, ephemeral)                         │
 │    camera, selection, open/locked building, hover, builder panel,    │
 │    ghost, fade phase, status easing values, First steps progress      │
 │    -> lost on reload (by design)                                      │
 └──────────────────────────────────────────────────────────────────────┘
          derived each frame: building status (closed/open/operating),
          labels, tooltips, minimap dots, Needs you list
```

- The world document MUST contain only what the operator decided in the world (placement, orientation, seed) plus progress that has no other source.
- Fleet state MUST NOT be written into the world document. In particular, members, their states and the training queue are **not** saved by the prototype, and MUST NOT be saved by the implementation; they come back from crew on load.
- Building status MUST be derived from fleet state on every update (section 6), never stored.

One exception sits on the boundary: **host staffing** (`staff`). In the prototype the three host droids exist only in the world, so their trained/training state is saved in the world document. In the live product the planner, sentinel and mechanic are real crew boxes. The implementation SHOULD derive host staffing from crew and keep `staff` only as a migration input (section 3.4 and open question Q1).

---

## 2. The world document

### 2.1 Schema (version 1)

The current format is produced by `wData()` (`index.html:2115`) and read by `wLoad()` (`index.html:2140`) after validation by `wCheck()` (`index.html:2131`).

**Top level**

| Field | Type | Required | Meaning |
|---|---|---|---|
| `version` | integer | MUST be written; read but not checked by the prototype | Format version. Currently `1`. |
| `buildings` | array of Building | MUST | Every placed building, sorted in build order (planner, sentinel, mechanic, then crews). Buildings that are being demolished are left out. |
| `seed` | unsigned 32-bit integer | SHOULD | Planet seed. Drives scatter placement, crater rings, channels and ground mottling ([02-world.md](02-world.md)). Missing: derived (section 3.2). |
| `biome` | string, a key of `BIOMES` | SHOULD | Planet biome. Only `"dust"` exists (`index.html:1933`). Unknown or missing: falls back to `BIOME0` = `"dust"`. |
| `staff` | object `{planner, sentinel, mechanic}` of numbers | MAY (prototype) | Host staffing per host building: `1` = staffed, `0` = empty, `0 < v < 1` = training progress. Missing: a placed host building counts as staffed. |
| `id` | string | MAY (read only) | Not written by the prototype. If present it is used to derive a seed for a save without one. |

**Building**

| Field | Type | Required | Meaning |
|---|---|---|---|
| `type` | `"planner"` \| `"sentinel"` \| `"mechanic"` \| `"crew"` | MUST | Building type ([03-buildings.md](03-buildings.md)). |
| `zone` | string | MUST when `type` is `"crew"`; ignored otherwise | Which crew the building houses. In the prototype this is the demo crew's id (`crew`, `site`, `box`, `ceremony`). In the live product it MUST be a stable crew identity (see Q2). |
| `x` | number, metres | MUST | World X of the building's origin. Builder placements are whole metres (1 m snap); the loader accepts any finite number. |
| `z` | number, metres | MUST | World Z of the origin. |
| `rot` | number, degrees | SHOULD (default 0) | Rotation about Y. Read as `Math.round(rot/90)` quarter turns, stored back as `0`, `90`, `180` or `270`. |
| `build` | number in [0, 1) | MAY | Construction progress, present only while the building is under construction. Rounded to 3 decimals. Absent means finished. |

Positions and footprints: each type's footprint polygon (`LAYOUT.footprint` for crew buildings, `HL[type].footprint` for host buildings, `index.html:567` and `index.html:1027`) is rotated by `rot` and translated by `(x, z)` (`tPoly`, `bRot`). Rotation is clockwise seen from above: `bRot(r,p) = [p.x·cos a + p.z·sin a, −p.x·sin a + p.z·cos a]` with `a = r·π/2`.

### 2.2 Validation (`wCheck`)

A document MUST be rejected as a whole (never partially loaded) when any rule fails. The prototype shows the reason in a toast: "That world can't load: <reason>".

| # | Rule | Message in the prototype |
|---|---|---|
| V1 | `buildings` is an array | `no buildings list` |
| V2 | every `type` is one of the four types | `building N: unknown type T` |
| V3 | `x`, `z` finite and `|x|, |z| ≤ TER` (`TER = 150` m) | `building N: position out of the terrain` |
| V4 | a crew building's `zone` names a known crew | `building N: no crew called Z` |
| V5 | at most one building per key (`planner`, `sentinel`, `mechanic`, `crew:<zone>`) | `two buildings for K` |
| V6 | every pair of footprints at least `WGAP = 1` m apart (polygon distance, tolerance 0.01 m) | `A and B overlap (1 m apart at least)` |
| V7 | build order: sentinel needs planner, mechanic needs sentinel, any crew needs mechanic | `the build order is planner, sentinel, mechanic, then crews` |

Notes:

- V3 checks the origin only, not the whole footprint. The builder's ghost checks the footprint's bounding box against `±TER` (`wbUpdate`). The implementation SHOULD check the footprint on load too (flaw F3).
- V6 uses the same polygon distance as the ghost (`polyDist`). Demo buildings are 10–14 m apart ([02-world.md](02-world.md)), far above the 1 m minimum.
- V7 checks presence only. A document can place a crew building while its mechanic shop still carries `build < 1`. That is legal: the builder gates *new* placements on the previous building being *finished* (`wbState`, `hostOk`), but loading does not re-check that (flaw F4).
- The implementation MUST also reject a `version` it does not know (newer than it supports) with a clear message. The prototype does not (flaw F1).

### 2.3 Annotated example

The demo world (`DEMO`, `index.html:2111`) as `wData()` writes it after a load, with the export's 2-space indentation:

```jsonc
{
  "version": 1,
  "buildings": [
    { "type": "planner",  "x": 0,   "z": 32,  "rot": 0 },   // Planner HQ, the plaza centre
    { "type": "sentinel", "x": -33, "z": 32,  "rot": 0 },   // Sentinel watch, west of it
    { "type": "mechanic", "x": 34,  "z": 32,  "rot": 0 },   // Mechanic shop, east of it
    { "type": "crew", "zone": "crew",     "x": -26, "z": -8,  "rot": 0 },  // one crew building per crew,
    { "type": "crew", "zone": "box",      "x": 26,  "z": -8,  "rot": 0 },  // in the order wData sorts them
    { "type": "crew", "zone": "site",     "x": -26, "z": -57, "rot": 0 },
    { "type": "crew", "zone": "ceremony", "x": 26,  "z": -57, "rot": 0 }
  ],
  "seed": 4106040100,        // PLANET_DEMO = bldSeed("fleet-world-demo") >>> 0, fixed for the demo
  "biome": "dust",
  "staff": { "planner": 1, "sentinel": 1, "mechanic": 1 }   // the demo comes fully staffed
}
```

The demo seed is `bldSeed("fleet-world-demo") >>> 0` = `4106040100`, with the hash in section 3.2.

A world saved mid-session, with a crew building 42 % built and the mechanic in training (60 % done):

```jsonc
{
  "version": 1,
  "buildings": [
    { "type": "planner",  "x": 3,  "z": 0,  "rot": 0 },
    { "type": "sentinel", "x": -20,"z": 2,  "rot": 90 },
    { "type": "mechanic", "x": 22, "z": 0,  "rot": 0 },
    { "type": "crew", "zone": "crew", "x": 0, "z": -30, "rot": 180, "build": 0.42 }  // resumes at 42 %
  ],
  "seed": 2716057123,                                   // random, made when the empty world started
  "biome": "dust",
  "staff": { "planner": 1, "sentinel": 0, "mechanic": 0.6 }   // sentinel empty; mechanic 60 % trained
}
```

On load:

- `build: 0.42` restarts the construction animation at 42 % (`consStart(B, 0.42)`). The remaining time is `(1 − 0.42) × CONS_S`, which is 4.6 s with `CONS_S = 8` s.
- `staff.mechanic: 0.6` resumes training with `left = TRAIN_S × (1 − 0.6)`, which is 4.8 s with `TRAIN_S = 12` s (`hstLoad`, `index.html:1648`).

### 2.4 Load procedure (`wLoad`)

The implementation MUST perform these steps in this order. Steps 2–7 MUST complete before the next frame is drawn, so the world never renders half loaded.

1. Validate (section 2.2). On failure: toast, keep the current world, return false.
2. Cancel any ghost placement in progress, then remove every placed building from the scene.
3. Place the document's buildings in build order (`BORDER = {planner:0, sentinel:1, mechanic:2, crew:3}`), each at `(x, z)` with `round(rot/90)` quarter turns. Host buildings are created on first use (`hostEnsure`). Crew buildings are bound to their crew's existing room group (`bFor`).
4. Set the planet: `planetSet(seed', biome)` where `seed'` is resolved as in section 3.2.
5. Clear every building's construction and demolition state, then restart construction for every entry with `build < 1`.
6. Load host staffing (`hstLoad`, section 3.4).
7. Clear the selection, frame the home view at once, save (so the normalised document replaces the input), repaint the builder.
8. Unless loading quietly: toast "World loaded · N buildings", or "An empty terrain: open the builder to place the Planner HQ" for an empty document.

### 2.5 When the world is saved

`wSave()` (`index.html:2118`) serialises `wData()`, keeps it in memory (`WMEM`), writes localStorage, and schedules the platform write. It is called on:

| Trigger | Where |
|---|---|
| A ghost is placed (new building or a move) | `wbPlace`, `index.html:2195` |
| Construction finishes, or is cancelled | `consDone`, `consCancel` |
| Every 2 s while a building is under construction | `consTick` (`B.cons.sv > 2`) |
| Demolition starts and finishes | `demoStart`, `demoDone` |
| Host training starts, is cancelled, finishes, and every 2 s during it | `hTrain`, `hCancel`, `consTick` |
| A new planet seed | World ▾ → New planet seed |
| Any load | `wLoad` step 7 |

The implementation MUST save on every operator decision listed above. Progress fields (`build`, training) SHOULD be saved at most every 2 s; more often is wasted work, and less often loses visible progress on reload.

### 2.6 Storage

```
                 wSave()
                    │
        ┌───────────┼────────────────────────────┐
        ▼           ▼                            ▼
   WMEM (memory)  localStorage               platform db (when available)
                  key "fleetworld.v1"        doc "data/users/<userId>/world"
                  value: JSON string         value: { json: <string>, at: <ms epoch> }
                  synchronous                debounced 1500 ms, skipped when the JSON
                  errors ignored             equals the last JSON written (WDBJ)
```

**localStorage** (`WKEY = "fleetworld.v1"`). This is the fast local copy, written synchronously on every save. Read failures and quota errors MUST be swallowed; the in-memory copy then serves reads (`wSaved`).

**Platform db** (`wPlatform`, `index.html:2120`, patch21). When the page runs inside the artifact viewer, `window.claude.use("db")` and `window.claude.use("user")` give a per-person document store and the user id.

- On boot the page reads `data/users/<id>/world`.
  - If it holds no `json`, the page writes the current world there.
  - If it holds a valid world different from the local one, and the URL has no `?world=` parameter, it loads that world quietly and closes the start screen. **The db copy wins over localStorage.**
- Writes are debounced by 1.5 s and record `at: Date.now()`. Failures are logged (`console.warn("world save", …)`) and never shown to the operator.
- Everything degrades to localStorage only when `window.claude` is missing or either capability resolves `null`.

In crew, the world document MUST be persisted server-side, **one per host** (`<data dir>/world/world.json`, doc 09 §6), shared by every operator login, and every edit journalled (decided 2026-12-05, Q13). A local cache MAY be kept, keyed by host, with the server copy authoritative. Only the in-app demo host keeps its sandbox in `localStorage` (`fleetworld.demo.v1`). The platform db path is a prototype artifact and MUST NOT be ported.

**Export** (`wExport`, `index.html:2209`) writes `JSON.stringify(wData(), null, 2)` as `fleet-world.json`. It goes through the `downloads` capability when present (toast "World exported" or "Export cancelled"); otherwise it uses a Blob URL and a temporary `<a download>` (revoked after 500 ms).

**Import** (`wImport`, `index.html:2211`) reads a file chosen through the hidden `#wimport` input. Non-JSON gives the toast "That file is not JSON". Valid JSON goes through `wLoad` (validation included) and closes the start screen on success.

### 2.7 Boot selection (`worldBoot`, `index.html:2147`)

| Condition (checked in order) | World loaded | Start screen |
|---|---|---|
| `?world=demo`; or no save (or `?world=reset`) and the URL has `?stress`, `?sub`, or a `#room…`/`#planner`/`#lead`/`#mechanic`/`#sentinel` hash | `DEMO` | no |
| `?world=empty` | empty, random seed | no |
| a valid saved world with ≥ 1 building | the save | no |
| otherwise | empty; the saved seed and biome if there are any, else a random seed | **yes** |

The exterior models of all four types are requested at boot (`extLoad` for each) so a ghost never waits for a fetch. The test-only URL parameters (`stress`, `sub`, `dt`, `hover`, `allsleep`) belong to the test build ([07-performance.md](07-performance.md) section 7); the implementation MAY keep `?world=demo|empty|reset` as developer switches, and MUST NOT let them overwrite a stored world without the operator acting.

---

## 3. Versioning and migrations

### 3.1 Version policy

- The document MUST carry `version`. The current value is `1`.
- The implementation MUST refuse a document whose `version` is greater than the newest it knows. It MUST say so and MUST NOT overwrite the stored copy.
- It MUST migrate older documents forward on load, in memory, one version at a time, then save the result in the newest format (the prototype's step 7 already re-saves normalised data).
- Adding an optional field with a safe default does not need a version bump. Changing a field's meaning or a key's identity does.

### 3.2 Seed resolution (patch28)

The prototype introduced `seed` and `biome` without bumping the version. The loader resolves the seed like this (`wLoad`, `index.html:2140`):

```
seed' = o.seed                                   if o.seed is present (coerced to uint32: seed >>> 0)
      = PLANET_DEMO                              if o is the built-in DEMO object
      = bldSeed("world:" + (o.id || JSON.stringify(o.buildings)))   otherwise (old saves)

bldSeed(str): h = 7; for each UTF-16 code unit c: h = (imul(h, 31) + c) >>> 0; return h     (index.html:1670)
```

- An old save without a seed therefore always gets the same planet, derived from its building list. After the first load it is re-saved *with* that seed, so later moves don't change the planet.
- New empty worlds get `planetRandom()` = `floor(random() × 4294967295) >>> 0`. That covers "Build your own", World ▾ → New empty terrain, and `?world=empty`.
- World ▾ → New planet seed rolls a new random seed, keeps the biome, and saves.
- An empty saved world (the start screen showing) keeps its seed and biome across reloads (`worldBoot` else-branch).
- The implementation MUST reproduce `bldSeed` exactly if it wants old exports to keep their planets. It SHOULD then reproduce the scatter generator bit for bit too; otherwise "same seed" only means "same seed number". See open question Q4.

### 3.3 Biome resolution

`planetSet(seed, biome)` accepts any string. Anything that isn't a key of `BIOMES` becomes `BIOME0` (`"dust"`). The implementation MUST keep this fallback, so a world from a server with more biomes still loads on one with fewer. The biome picker (a server bootstrap choice by the admin) is out of scope for now ([01-overview.md](01-overview.md)). The document MUST still carry `biome`.

### 3.4 Staffing resolution (patch23)

`hstLoad(o)` (`index.html:1648`), for each host type `t`:

```
v = o.staff[t]                      if o.staff and o.staff[t] are present
  = 1 if some building has type t   otherwise (old saves and the demo: fully staffed)
  = 0                               otherwise
has(t)      = v >= 1
training(t) = 0 < v < 1  ->  { left: TRAIN_S × (1 − v), dur: TRAIN_S }
```

`wData` writes `staff[t]` as `1` when staffed, `max(0.001, round3(1 − left/dur))` while training (so a training just started is never saved as 0 = empty), else `0`.

### 3.5 Building gap (patch19 → patch22)

Self-built worlds once required 2 m between footprints. patch22 lowered it to `WGAP = 1` m. Every old save still validates, since its buildings are at least 2 m apart. No migration is needed. A future change that *raises* the gap MUST either migrate (nudge buildings apart) or grandfather old positions; it MUST NOT make old saves fail V6 silently.

### 3.6 Migration table for the implementation

| From | To | Step |
|---|---|---|
| no `version` | 1 | Treat as 1. Every document the prototype ever wrote has `version: 1`. |
| 1 without `seed` | 1 | Derive the seed (section 3.2), save. |
| 1 without `biome` | 1 | `"dust"`, save. |
| 1 without `staff` | 1 | Each placed host building counts as staffed (prototype only; live staffing comes from crew). |
| 1 with prototype crew ids (`crew`, `site`, `box`, `ceremony`) | 2 (proposed) | Map each `zone` to the live crew it means (Q2). Drop buildings whose crew no longer exists, and tell the operator. |
| 1 with `staff` | 2 (proposed) | Ignore it when crew reports the host roles. Keep it only while host roles are not yet backed by crew. |

**Proposed version 2** (SHOULD, to be settled with doc 09): `zone` becomes `crew`, a stable crew key (for example the repository slug, `owner/name`); `staff` is removed; a `host` field names the host the world belongs to.

---

## 4. Fleet-side entities, as the world reads them

The world only *reads* these. Every field the world shows MUST come from crew in live mode. The prototype fills them from constants and a simulation; section 8 lists which.

### 4.1 Crew (a "zone" in the prototype)

Built in `index.html:623` (`ZONES`) and `found()` (`index.html:2628`).

| Field | Type | Meaning | Live source |
|---|---|---|---|
| `id` | string | Short id, the repository name lower-cased (`found`: `repo.split("/")[1].toLowerCase()`) | crew |
| `repo` | string `owner/name` | The repository the crew works on | crew |
| `color` | hex int | The crew's colour: sign, bands, label, minimap. New crews take the first unused colour of `[0xff2457, 0x00a8c6, 0xffc400, 0xe0349b, 0x2f6bff, 0xff7a00, 0xa23cff, 0x00c46a]`, else `0x5fd6ff` | world-assigned (Q3) |
| `seats` | int | Always 10 (`ROOM.seats`, `MAXSEATS`) | crew bench size |
| `members` | Member[] | Its boxes | crew |
| `queue` | TrainingEntry[] | Members being trained (hired) | crew |
| `feed` | FeedEntry[] | Its activity, newest first, capped at 30 | crew events |
| `ready`, `prs`, `merged` | int | Board counters shown on the room's screen | crew/GitHub |

The building binding is `Z.B` (the crew's building object), with `Z.placed` and `Z.rise` (0–1 construction rise used by the interior).

### 4.2 Member (a box, drawn as a droid)

Constructor `mem(box, agent, role, state, doing, q, want)` at `index.html:622`.

| Field | Type | Required | Meaning |
|---|---|---|---|
| `box` | string | MUST | The box id, unique on the host. Prototype ids like `claude-reviewer`, `codex-builder` or `site-builder-2` are **demo box ids only**. They carry no meaning and MUST NOT select anything. |
| `role` | `"triage"` \| `"builder"` \| `"reviewer"` | MUST | **The role alone selects the droid's model, paint, framing and behaviour** (`ROLES`, `index.html:565`; doc 04). |
| `agent` | string | MAY | The vendor or engine behind the box (prototype values: `claude`, `codex`, `grok`, `kimi`). Free text shown on the card at most. It MUST NOT select the model, paint, colours or behaviour (see flaw F9 for where the prototype still uses it). |
| `state` | `"working"` \| `"idle"` \| `"asleep"` \| `"held"` \| `"silent"` | MUST | Live state (section 5.3). Display words: working, idle, asleep, **paused** (for `held`), silent (`SWORD`, `index.html:561`). Colours: working `#f7bd4e`, idle `#5fce9b`, asleep `#7f97b0`, silent `#ff5147`, held `#8aa0b8` (`SC`, `index.html:560`). |
| `doing` | string | SHOULD | What it is doing, e.g. `building crew#931`. Shown on the card and in lists. Empty when idle. |
| `q` | string[] | MAY | Its own queue of issue references, shown on the card. |
| `ab` | int | MAY | Sessions aborted in the last 24 h; lowers the displayed health a little. |
| `want` | `{why, cls, pri, at, held}` \| null | MAY | Why a stopped (asleep) box wants to wake: reason text, class 0–3 (`a person waits`, `finishing work`, `new work`, `board sweep`), priority 0–3, since (sim seconds), ticks held. Scheduler input. |
| scheduler marks | `kept`, `byHand`, `byTick`, `startedTick`, `since`, `stoppedFor`, `heldWhy`, `heldPos` | MAY | Set by the prototype's scheduler (`schedTick`, `index.html:990`); shown in the Host → Scheduler window. In live mode they come from crew's scheduler. |

The **droid** (`addDroid`, `index.html:825`) is the view object for a member: `{u: member, Z: crew, root, st: seat, body, ring, …}`. Its seat (`st`) is the station the member occupies. A triage takes the desk in the manager's office; builders and reviewers take cubicles (`pickSeat`). Seat assignment is a view concern, except that crew's bench order SHOULD map to seat order if crew has one (doc 05).

### 4.3 Training entry (a hire in progress)

`Z.queue` entries, made by `train()` (`index.html:2614`): `{role, agent, left, dur, st}`.

- `dur = TRAIN_S = 12` s in the prototype; `left` counts down only while the building is fully built (`Z.rise ≥ 1`).
- `st` is the reserved seat. Reserving takes CPU and memory at once (`COST = {cpu: 2, mem: 4}`); cancelling returns them (`cancelTrain`).
- When `left ≤ 0` the entry becomes a member with id `<crew>-<role>` (`-<n>` for the second and later of that role), state `idle`. It logs "hired · minted, started and on duty".

Refusal reasons, in order (`trainWhy`, `index.html:2608`): building not placed or not finished; no free seat (all 10 taken); a second triage; the wrong seat kind for the role; no seat of the right kind; not enough CPU (needs 2); not enough memory (needs 4 GiB). In live mode the duration and the refusals MUST come from crew's hire flow (doc 09). The progress bar MUST show real progress, or an honest indeterminate state, never a fixed 12 s fiction.

### 4.4 Host chairs and host staffing

The three host roles live in host buildings. The prototype keeps two separate records for each:

- **The chair object** (the droid's live state): `LEAD` (planner, `index.html:920`), `SENT` (sentinel, `index.html:940`) and `MECH` (mechanic, `index.html:941`). Each has `{box, agent, role, state, doing, q, ab, fleet:"host", since}`. `LEAD` adds `proposals[]`, `plans[]`, `decisions[]`, `escalations[]` and `lastDecision`.
- **Staffing** (whether the building holds its droid): `HST = {planner, sentinel, mechanic}`, each `{has: bool, q: null | {left, dur, sv}}` (`index.html:1646`).

A host building holds **exactly one** droid. Train is disabled while it is staffed or training (`hWhy`, `index.html:1650`). The reasons, in order: not placed; still being built; being demolished; already staffed ("one per building"); in training.

In the live product the chair state MUST come from crew's host roles. Staffing SHOULD be derived as "crew reports a box with this host role on this host" (Q1).

### 4.5 Findings, remedies, needs (sentinel and mechanic)

`SUST = {n, findings[], cleared[]}` (`index.html:1401`):

- A **finding** is `{id: "F-<n>", kind, sev: "warn"|"critical", subj, fleet, ev, opened, state:"open"|"cleared", diag, rem, d?, t}`. Kinds: `silent`, `limited`, `spend-spike`, `held-long`, `account-near-limit`.
- A **diagnosis** (`diag`) is `{what, checked[], ruled[], verdict: "no-action"|"needs-action"|"needs-human", remedy?, note?}`.
- A **remedy** (`rem`) is `{action, state: "proposed"|"running"|"done", at, by?}`. Actions are from a fixed list: hold, restart, restage, drain.

**Needs you** (`needs()`, `index.html:1438`) is derived, never stored:

- unapproved planner proposals;
- remedies in state `proposed`;
- diagnoses with verdict `needs-human`;
- minus the ones the operator dismissed (`NDISMISS`, session only).

Critical items sort first, then mechanic, sentinel, planner.

All of this is crew data (doc 09). The world reads it for the Needs you panel, the sentinel's and mechanic's activity, and the instrument screens pulsing red while a critical finding is open.

### 4.6 Activity feed entry

`log(Z, box, what)` (`index.html:2596`) makes `{t: "HH:MM", z: crewId, box, what}`. It is prepended to the global `FEED` (capped at 60) and to the crew's `Z.feed` (capped at 30). In live mode these MUST be crew events (section 7).

### 4.7 Host capacity, policy, scheduler

- `HOST = {cpu:{used,total:32}, mem:{used,total:96}, pool:{used:212,total:500}}` (`index.html:618`): placeholder totals.
- `POLICY` (`index.html:943`) mirrors crew's `host.conf` keys and GET/POST `/api/policy`.
- `SCHED` (`index.html:981`) mirrors the scheduler's awake list and queue: decisions, reasons, positions.

These are shown in HUD windows ([02-world.md](02-world.md)). They feed the world's visuals only through member states. In live mode they MUST come from crew's API.

### 4.8 The building runtime object

The world's own runtime record for a placed building (`newB`, `index.html:2039`). This is view state plus a pointer to fleet data. It is listed here because the state machines below refer to its fields.

| Field | Meaning |
|---|---|
| `t`, `L`, `Z` | Type, layout (footprint, door, …), crew (crew buildings only) |
| `x`, `z`, `r`, `placed` | Placement; `r` is quarter turns 0–3 |
| `root`, `inner`, `ext`, `parts` | Scene groups: the whole building, its interior, its exterior model, the named exterior parts `[{n, o, y, mats}]` (contract in [03-buildings.md](03-buildings.md)) |
| `k`, `ka` | Open amount 0–1 (roof lift) and the last applied value |
| `cons` | `{p, sv}` while under construction (progress, save timer) |
| `demo` | `{p}` while being demolished |
| `fx` | Construction or demolition effects group |
| `st`, `need` | Derived status (`"closed"|"open"|"operating"|null`) and what a closed building needs |
| `sv` | Eased status values `{lit, act, shut, spin, hi}` |
| `sfx` | Status props (shutters, plate, steam, sparks, dish) |
| `stF` | Forced status (debug only) |
| `ti`, `gl`, `tints`, `shell`, `glow`, `lip`, `lab`, `pick` | Hover and selection emphasis, accent materials, ground band, label element, pick volume |
| `h`, `span` | Height (from the exterior's bounding box, at least 3 m) and the larger plan dimension + 0.7 m |
| `lights` | Interior point lights harvested into the light pool ([07-performance.md](07-performance.md)) |

---

## 5. State machines

### 5.1 Building lifecycle

```
                      Place (builder ghost valid, wbPlace)
   ┌──────────┐  ─────────────────────────────────────────▶ ┌──────────────────┐
   │ UNPLACED │                                              │ UNDER            │
   │ (locked/ │ ◀─────── Cancel (consCancel) ─────────────── │ CONSTRUCTION     │
   │  next/   │                                              │ p: 0 → 1 over 8 s│
   │  ready)  │                                              └────────┬─────────┘
   └────▲─────┘                                       p ≥ 1 (consDone)│
        │                                                             ▼
        │ demolition done (demoDone, 4 s)                     ┌───────────────┐
        │                                                     │ STANDING      │
   ┌────┴──────────┐   Demolish confirmed (demoStart)         │ status: closed│
   │ DEMOLISHING   │ ◀──────────────────────────────────────── │ / open /      │
   │ p: 0 → 1, 4 s │   (not while dependants stand: wbProt)    │ operating     │
   └───────────────┘                                          └──┬────────▲───┘
                                                    Move (wbStartPlace)  │ Place / Esc
                                                                 ▼        │ (restores old spot)
                                                          ┌──────────────┴┐
                                                          │ MOVING (ghost)│
                                                          │ unplaced while│
                                                          │ the ghost is  │
                                                          │ held          │
                                                          └───────────────┘
```

| From | Event | Guard | To | Effects |
|---|---|---|---|---|
| unplaced | Place | `wbState` is `next` or `avail` (previous host building finished); ghost valid: inside ±150 m, ≥ 1 m from every footprint | under construction (`p = 0`) | `consStart`; save; toast "Building … · about 8 s"; builder row shows "building N%" |
| under construction | tick | — | same, `p += dt/8` | animation applied; save every 2 s; label and builder bar update every 0.25 s |
| under construction | `p ≥ 1` | — | standing | `consClear`; crew rooms rise to 1; toast "…is finished…" with the next step; save; for a crew building the First steps item "found" is ticked |
| under construction | Cancel | — | unplaced | effects removed; save; toast "Stopped building … · the site is clear" |
| standing | Move | — | moving | the building is unplaced; the ghost starts at its old spot and rotation |
| moving | Place | ghost valid | standing (no construction) | save; toast "… moved" |
| moving | Esc / cancel | — | standing at the original spot | — |
| standing | Demolish (asks "Demolish · discharge N?") | `wbProt` is empty: no sentinel standing for the planner, no mechanic for the sentinel, no crew building for the mechanic | demolishing | discharge (section 5.3); closes if open; save; toast "Demolishing … · N discharged" |
| demolishing | `p ≥ 1` | — | unplaced | save; toast "The … is gone" (crew: "· its crew waits, stopped, for a new building"; prototype only: live, the fleet is deleted) |

Opening is orthogonal to the lifecycle and only allowed while standing:

```
 closed view (k = 0) ──click / select zone, chair or droid──▶ fade out 0.2 s ──▶ LOCKED (k: 0 → 1 over 0.5 s)
        ▲                                                                              │
        └──── fade in 0.3 s ◀── fade out 0.2 s ◀── Esc / World / home / minimap ───────┘
```

Opening is refused with a toast while under construction or being demolished. Details are in [02-world.md](02-world.md) and [03-buildings.md](03-buildings.md).

Unlock gating (`wbState`, `index.html:2156`):

- **placed**: the building stands.
- **locked**: the previous host building in order is not finished.
- **next**: the next host building, or the first unplaced crew.
- **avail**: any other unplaced crew once the mechanic shop is finished.

### 5.2 Host staffing (one droid per host building)

```
                Train (T)            left ≤ 0
   ┌───────┐ ───────────▶ ┌──────────┐ ──────────▶ ┌──────────┐
   │ EMPTY │              │ TRAINING │             │ STAFFED  │
   │       │ ◀─────────── │ 12 s     │             │ (droid   │
   └───▲───┘   Cancel     └──────────┘             │  shown)  │
       │                                           └────┬─────┘
       └──────────── building demolished (discharged) ──┘
```

| From | Event | Guard (`hWhy`) | To | Effects |
|---|---|---|---|---|
| empty | Train | building placed, finished, not being demolished | training | toast "Training the <role> in the <building>"; save |
| training | tick | — | training | `left −= dt`; save every 2 s; info panel repaints if this host is selected |
| training | `left ≤ 0` | — | staffed | droid shown with a "+1 <role>" float; toast "The <role> is on duty…"; First steps "train" ticked; save |
| training | Cancel (click the queue slot) | — | empty | toast "Cancelled: the <building> stays empty"; save |
| staffed or training | Demolish | — | empty | "discharged" float over the droid; save |

The host droid's mesh is visible only while staffed (`consTick` sets `b.root.visible = h.has`).

### 5.3 Crew member (droid) as the world sees it

```
          hire (training entry completes)
                     │
                     ▼
   ┌──────────────────────────────────────────────────────────────┐
   │                         AWAKE                                │
   │   ┌────────┐  claims work / admitted by tick  ┌──────────┐    │
   │   │  IDLE  │ ────────────────────────────────▶│ WORKING  │    │
   │   │        │ ◀──────────────────────────────── │          │    │
   │   └────────┘   result (PR / approve / label)  └──────────┘    │
   └──────┬────────────▲───────────────┬──────────────▲────────────┘
  stopped │            │ woken / started│ Pause /      │ Resume /
  by tick │            │ by tick or hand│ Stop / demo- │ Start / Wake
          ▼            │                ▼ lish         │
     ┌─────────┐───────┘           ┌────────┐──────────┘
     │ ASLEEP  │                   │  HELD  │  ("paused")
     └─────────┘◀──┐               └────────┘
          │        │ 2.6 s
          │        └───────── Restart ◀──────┐
          │                                  │
          └──── (any awake state) ── no signal ──▶ ┌────────┐
                                                   │ SILENT │
                                                   └────────┘
```

| From | Event | To | Source in live mode | Prototype source |
|---|---|---|---|---|
| (training) | hire completes | idle | crew hire | `trainTick` |
| idle | claims an issue | working, `doing = "building/reviewing/triaging <ref>"` | crew | `simTick` every 4.5 s, p = 0.7 if the board has ready items |
| working | result | idle; log "opened PR …" / "approved …" / "labelled … ready"; float "+1 PR" / "+1 merged" / "+1 ready" | crew + GitHub | `simTick`, p = 0.6 |
| asleep | the scheduler admits it | working (`doing` from its wake reason) | crew scheduler | `schedTick` every 20 s |
| idle | the scheduler makes room | asleep (`stoppedFor`) | crew scheduler | `schedTick` |
| asleep | woken (Wake, Start, or "woke on work") | idle | crew | commands; `simTick` p = 0.3 |
| any but silent | Pause / Stop (room) / Pause all | held | crew stop/hold | commands |
| held | Resume / Start / Wake | idle | crew | commands |
| any | no tick from an awake box | silent | crew instruments | a one-off demo timer: `kimi-reviewer` goes silent 6 s after load (`index.html:2601`) |
| silent | Restart | asleep, then idle after 2.6 s (spawn effect, log "restarted · signal back") | crew restart | `restart` command |
| any but silent | its building is demolished | held, `doing = "discharged · its building is coming down"` | the box is deleted (`crew box rm`; decided 2026-12-05) | `demoStart` |
| any | remedy "restart <box>" runs | asleep, then idle after 2.6 s | host remedy | `runRemedy` |

**Discharge semantics.** Demolishing a crew building *holds* its members; it does not delete them. They stay in the crew, unhoused, until a new building is placed for the crew. The confirm button counts them: "Demolish · discharge N?" with N = `Z.members.length`. **This is superseded in the live product (decided 2026-12-05, doc 09 §3.6):** discharge **deletes** each member's box and everything belonging to it (`crew box rm`), and demolish then **deletes** the fleet (`crew fleet rm`). Demolish normally happens on an empty building; discharge is the escape hatch for one that still has droids. Host buildings follow the same rule, in reverse build order. The prototype's "held, unhoused" behaviour MUST NOT be ported.

**Who counts as staffing** (section 6): `held` and `asleep` members count as present; `silent` members do not; members still in training do not exist yet.

### 5.4 Host chair (planner, sentinel, mechanic) as the world sees it

The chair states are the same five. In the prototype:

- **Planner** (`leadTick`, `index.html:1350`) cycles at random. Each period it picks silent (p = 0.05), working (0.52), idle (0.29) or asleep (0.14); a silent planner always comes back idle next. Periods: silent 90 s (then it returns by itself), asleep 22 s, otherwise 35–55 s. Toast "The planner went silent · restart it".
- **Sentinel** turns `working` while it diagnoses the oldest finding without a diagnosis (6 s), then `idle`.
- **Mechanic** turns `working` while it writes a remedy for a `needs-action` diagnosis (5 s), then `idle`. With `MECHANIC_AUTONOMY = ring1` the remedy runs at once; otherwise it waits in Needs you.
- `chairRestart` (`index.html:1263`) brings a silent chair back to `idle`.

All of this is simulation. In live mode the chair states MUST be the real host roles' states.

### 5.5 Findings pipeline

```
 instruments ──open──▶ FINDING (no diag) ──sentinel 6 s──▶ DIAGNOSED
                                                    ├─ verdict no-action    ─▶ (stays listed; cleared by its cause)
                                                    ├─ verdict needs-human  ─▶ Needs you (Done)
                                                    └─ verdict needs-action ─mechanic 5 s─▶ REMEDY proposed
                                                                                 ├─ ring1: runs at once
                                                                                 └─ else Needs you (Approve) ─▶ running ─▶ done
 a silent finding clears when its box ticks again ("ticking again")
```

This is crew data and crew logic. The world MUST only display it.

---

## 6. Derived building status

Computed for every placed building on every status tick (`bState`, `index.html:1915`). The visuals and timings are in [03-buildings.md](03-buildings.md).

```
if not placed, or under construction, or being demolished, or the exterior is not loaded:  status = none
if forced (debug):                                                                          status = forced
crew building:
    present = members whose state is not "silent"            (held and asleep count; training does not exist yet)
    need    = [r for r in ("triage", "builder", "reviewer") if no present member has role r]
    if need not empty:                         closed   (label "closed · needs <r> · <r>")
    else if any present member is "working":   operating
    else:                                      open
host building (planner HQ / sentinel watch / mechanic shop):
    if not staffed:                            closed   (needs "<role>")
    else if the chair's state is "silent":     closed   (needs "<role> (no signal)")
    else if the chair's state is "working":    operating
    else:                                      open
```

- Status MUST be derived, never stored or exported.
- Transitions between derived statuses MUST ease (0.6 s, real clock; [03-buildings.md](03-buildings.md)), so a member flickering between idle and working doesn't make the building strobe.
- Every place that shows status (label, tooltip, minimap dot, the building's own visuals) MUST use the same derived value.
- The demo crew "box" is **closed** by design: it has no triage.

---

## 7. Events

The world is driven by changes in fleet state and by operator actions. The prototype has no event bus: functions mutate state and call `paintAll()`. The implementation SHOULD put an explicit event layer between crew and the world. Below are the events the world needs and what each does in the world.

### 7.1 Events consumed from crew (live)

| Event | Payload (minimum) | World effect |
|---|---|---|
| `crew.added` / `crew.removed` | crew id, repo, colour | the builder lists a new crew row / the row and any building go (Q2) |
| `member.added` (hired) | crew, box, role, agent? | droid spawns at its seat with a spawn effect; "+1 <role>" float; feed "hired · minted, started and on duty"; toast "<box> is on duty in <crew>"; First steps "train" |
| `member.removed` | crew, box | droid removed; its seat freed |
| `member.state` | box, state, doing | droid behaviour and pose; building status re-derived; labels, lists, portrait overlay |
| `member.result` | box, kind (PR opened / approved / labelled ready), ref | float "+1 PR" / "+1 merged" / "+1 ready"; feed line; board counters |
| `training.progress` | crew, role, seat?, progress or eta | the seat's training ring and queue slot; progress bar |
| `chair.state` | role (planner/sentinel/mechanic), state, doing | host droid behaviour; host building status |
| `finding.opened` / `finding.cleared` / `finding.diagnosed` | the finding | sentinel activity, instrument screens (red while any critical finding is open), Needs you, toast "sentinel · <kind> opened · <subj>" |
| `remedy.proposed` / `remedy.running` / `remedy.done` | the remedy | mechanic activity, Needs you, toast "host runs: …" |
| `proposal.*` | planner proposal | Needs you |
| `capacity` | cpu, memory, pool totals and use | Host bars; training refusals |
| `feed` | t, crew, box, text | Activity panel, crew feed |

### 7.2 Events emitted by the world (operator actions)

| Action | Payload | In the prototype | Live mapping (doc 09) |
|---|---|---|---|
| place / move / demolish building, cancel construction, new planet seed | world document | `wSave` | save the world document (server) |
| train member | crew, role, seat? | `train` | crew hire |
| cancel training | crew, entry | `cancelTrain` | crew cancel hire |
| train host droid / cancel | host role | `hTrain` / `hCancel` | provision or cancel the host role (Q1) |
| demolish with discharge | crew or host role, box list | `demoStart` | `crew box rm` each box, `crew fleet rm` the fleet, then remove the building (doc 09 §3.6) |
| pause / resume, restart, wake, stop room, start room, pause all, restart all, wake all | box(es) | command handlers (`index.html:2826–2836`) | crew box actions |
| approve / dismiss a need | need id | `need:ok`, `need:no` | crew approve; dismiss is a crew reject for every source (`/api/queue/reject`, decided 2026-12-05) |
| message a member | box, text | `MSGS` | crew messages |

### 7.3 UI side effects (all derived)

- **Toasts** (`toast(msg, kind)`): kinds `ok`, `warn`, `bad`; each lasts 4.1 s.
- **Floats** (`floatAt`): text rising over a droid, removed after 1.9 s, not shown on phone widths.
- **First steps** (`done(k)`): ticks the item and toasts "✓ …". Steps: `room`, `member`, `message`, `alert`, `train`, `found`. They are kept for the session only.
- **Pings** (`PINGS`): minimap pulses at a silent droid's spot for 5 s (rate 0.8).

---

## 8. Placeholder data vs live data

Everything below that is not "world" MUST come from crew in live mode. A demo mode MAY keep a fixed dataset, but it MUST be labelled as demo data in the UI (the prototype shows a "concept · placeholder data" tag in the top bar, `index.html:453`).

| Data | Prototype source | Live source | Notes |
|---|---|---|---|
| Building placement, rotation, construction progress | world document | world document (server) | Owned by the world. |
| Planet seed, biome | world document | world document | Owned by the world. |
| Host staffing (`staff`) | world document + `HST` | crew host roles | Q1. |
| Crews: id, repo | `ZONES` constant: `crew` (heavy-duty/crew), `site` (la-familia/site), `box` (heavy-duty/box), `ceremony` (heavy-duty/ceremony) | crew | The demo ids are only demo crews. |
| Crew colours | constants in `ZONES` (crew `0x2f6bff`, site `0xff7a00`, box `0xa23cff`, ceremony `0x00c46a`) | world-assigned, stable per crew | Q3. |
| Members (box ids, roles, states, doing, queues) | `ZONES[].members`: 17 demo members | crew | Box ids such as `claude-triage`, `codex-builder`, `grok-reviewer`, `kimi-reviewer`, `site-builder-2`, `box-codex` are demo box ids; the vendor-like prefixes mean nothing and MUST NOT select a model. |
| Vendor (`agent`) | in `mem()` | crew (optional) | Text only. |
| Aborted sessions | `ABORTED` constant (`index.html:640`) | crew session history | |
| Board (ready issues, PRs) | `BOARD` constant (`index.html:643`), `ready/prs/merged` counters | GitHub via crew | |
| State changes | `simTick` random walk every 4.5 s | crew events | MUST NOT run in live mode. |
| "kimi-reviewer goes silent" | 6 s timer (`index.html:2601`) | crew instruments | Demo-only scripted alert. |
| Planner, sentinel, mechanic states | `leadTick`, `sustTick` random and scripted | crew host roles | |
| Planner plans, proposals, decisions, escalations | `LEAD` constants (`index.html:920`) | crew planner | |
| Findings, diagnoses, remedies | `seedSust()` + `sustTick` | crew sentinel and mechanic | |
| Host capacity | `HOST` constants (CPU 32, memory 96 GiB, pool 212/500) | crew host | |
| Per-box cost | `COST = {cpu:2, mem:4}`; scheduler `BOXMEM` builder 8 / others 4 GiB, `BOXCPU` builder 4 / others 2 | crew policy | The two tables disagree (flaw F7). |
| Policy keys | `POLICY` constant (`/etc/heavy-duty/host.conf`) | GET/POST `/api/policy` | |
| Scheduler queue and decisions | `schedTick` every 20 s | crew scheduler | |
| Spend figures, accounts | computed from random draws and `u.agent` (`index.html:1459`) | crew spend | See flaw F9. |
| Training duration | `TRAIN_S = 12` s | crew hire progress | |
| Construction and demolition durations | `CONS_S = 8` s, `DEMO_S = 4` s | world (cosmetic) | World-owned: they are animations, not fleet operations (Q6). |
| Activity feed | `log()` calls from the simulation + 3 seeded lines | crew events | |
| Messages | `MSGS`, canned replies | crew messages | |
| Seat assignment | `pickSeat` first-free | world, from crew order if any | |

---

## 9. Identity and naming rules

- **Building key**: `planner`, `sentinel`, `mechanic`, or `crew:<crewKey>`. At most one building per key (V5).
- **Crew key**: the prototype uses the lower-cased repository name. Two crews on repositories with the same name under different owners would collide (flaw F5). The implementation MUST use a key that is unique on the host (Q2).
- **Hired member ids** in the prototype: `<crewId>-<role>` and `<crewId>-<role>-<n>`. In live mode the box id comes from crew.
- **Seat colours**: slot `i` (0–9) uses `SLOTS[i]` (Red `#ff4646`, Orange `#ff8f1f`, Yellow `#ffd400`, Lime `#95f53a`, Mint `#2cf5a6`, Cyan `#27d4ff`, Blue `#3e6bff`, Violet `#9a5cff`, Magenta `#ff40c8`, White `#f2f4ff`). These follow the crew station standard (doc 05).
- **Host building colours** (`BT`, `index.html:693`): Planner HQ `#ffb050`, Sentinel watch `#ff3030`, Mechanic shop `#3cff64`.

---

## Known flaws

- **F1. Version not checked.** `wCheck` ignores `version`. A future v2 document would be read as v1. Fix: section 3.1.
- **F2. No transactional save.** localStorage and the db are written independently. A db write failure is only logged, and on the next boot an older db copy can win over a newer local one (the db is preferred whenever it differs). The implementation SHOULD compare the `at` timestamps, or make the server the only authority.
- **F3. Origin-only bounds check on load.** `wCheck` checks `|x|, |z| ≤ 150` for the origin only, so an imported building's footprint can hang off the terrain. The ghost checks the full footprint box.
- **F4. Build order checked by presence only.** A document can contain a crew building while its mechanic shop is still under construction. Loading accepts it, though the builder would never allow it.
- **F5. Crew keys collide.** The crew id is the repository *name* only.
- **F6. Members not tied to the world.** Members, training queues and discharged (held) states live only in memory. A reload brings back the demo crews in their initial states, even after a demolition held them. In live mode crew owns them, so this goes away; but the demo MUST NOT pretend to persist them.
- **F7. Two resource tables.** `COST` (training reservation: 2 CPU, 4 GiB) and the scheduler's `BOXMEM`/`BOXCPU` (builder 8 GiB / 4 CPU, others 4 GiB / 2 CPU) disagree, and the scheduler overwrites `HOST.mem.used` every tick.
- **F8. Host staffing is world data.** Host droids are trained in the world and saved in `staff`. In the live product this would invent boxes the host doesn't have.
- **F9. The vendor still leaks into visuals and numbers.** The role selects the droid model (`ROLES[role].file`), but the prototype still reads `agent`:
  - the placeholder body shown before the role models load is tinted by `VC[agent]` (`makeBody`, `index.html:808`), and so is its visor (`index.html:2577`);
  - member names in lists are coloured by `VCS[agent]` (`index.html:2764`, `2894`, `2904`), and the phone list shows the vendor's initial;
  - spend marks `agent === "grok"` as unpriced and picks accounts from `ACCT[agent]` (`index.html:1459–1460`);
  - training picks a vendor by rotation from `AGENTS = ["claude","codex","grok","kimi"]` (`index.html:2623`);
  - the stress build fills rooms with members whose `agent` is `codex`/`c7`.
  All of these MUST be removed or made vendor-neutral. Colour by role or by seat; take spend from crew.
- **F10. Demo box ids look like vendor names.** `claude-builder`, `codex-reviewer` and the like read as if they mean something. A new demo dataset SHOULD use role-and-crew ids (`crew-builder-1`).
- **F11. `rot` accepts any number.** It is rounded to quarter turns silently; 45° becomes 90°. The loader SHOULD reject non-multiples of 90.
- **F12. Dismissed needs are session-only** (`NDISMISS`). A dismissed item comes back after a reload.

## Open questions

- **Q1. Host staffing in live mode.** Are the planner, sentinel and mechanic always present on a crew host (then "train" is provisioning, or doesn't exist), or can a host run without them? This decides whether `staff` survives and what "Train" means for a host building.
- **Q2. Crew identity in the world document.** Which stable key does crew offer for a crew (id, repo slug)? What happens to a saved building whose crew is deleted: dropped silently, kept as an orphan shell, or shown as "unassigned"?
- **Q3. Crew colours.** Are they assigned by the world (first free of eight, as the prototype does), stored in crew, or derived from a hash of the key? They must be stable across reloads and devices.
- **Q4. Seed determinism across implementations.** Must an exported world reproduce the *same* scatter in the new implementation, or only the same seed number? If the former, the prototype's generator (`planetScatter`, `index.html:1975`, with its `bldRand` stream) becomes part of the format.
- **Q5. Where dismissals live.** Should "Dismiss" on a need be a crew action (acknowledge) or a local view filter? **Decided 2026-12-05:** a crew action. A real reject verb (`POST /api/queue/reject`, `crew queue reject`) dismisses planner proposals, mechanic remedies and sentinel findings (doc 09 §3.5).
- **Q6. Construction time.** Is construction purely cosmetic (8 s), or should it reflect real provisioning of the crew room (and then come from crew)?
- **Q7. Per-operator vs per-host worlds.** The prototype keeps one world per person (`data/users/<id>/world`). If several operators share a host, do they share one layout? **Decided 2026-12-05:** yes. One world per host, every operator login may edit it, every change journalled (doc 09 §6).
