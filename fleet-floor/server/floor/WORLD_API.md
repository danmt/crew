# Fleet World's API (#932)

The contract between the collector (`floor/world.py`, `floor/jobs.py`,
`floor/queue.py`, `floor/server.py`) and the world page (`fleet-floor/index.html`,
built from `fleet-floor/src/`). The page's fixture,
`fleet-floor/test/fixtures/world-state.json`, is checked against a live answer by
`fleet-floor/test/floor/world.sh` (every key, the same type); the rules are pinned
in-process by `fleet-floor/test/world-rules.py`.

The routes here are unversioned and unchanged. What a client watches live — an
event stream, a heartbeat, each fleet's CI traffic, the API's version — is the
versioned `/api/v1/…`, in [API.md](API.md) (#1046).

## The door

- **Auth.** Every route below is behind the floor's Basic login, as `/` is. No
  route answers anything before it: an unauthenticated request is `401`.
- **The front alone.** The world is the host's. A fleet's child floor answers
  every `/api/world…` route with `404` and the host job verbs with `400`; the
  page asks the front (`/api/world…`, never `/f/<id>/api/world…`).
- **Mutations.** `PUT /api/world`, every `POST` and `DELETE` under
  `/api/world/`, `POST /api/queue/reject`, `POST /api/queue/answer` and
  `POST /api/planner/request` require:
  - `Content-Type: application/json` (anything else: `403`);
  - `X-Crew-Floor: 1` (missing: `403`), which no form can send and which forces a
    CORS preflight the floor never grants;
  - no `Sec-Fetch-Site: cross-site` (`403`).
  The `403` body is `{"ok": false, "error": "<which>"}`.
- **Errors.** Every JSON error is `{"ok": false, "error": "<one sentence>"}`,
  sometimes with `busy: true` (the host's one job slot is held) and an `etag`
  (a stale layout). A known path with the wrong method is `405`; an unknown
  path under `/api/world/` is `404`; a fault in the collector is `500` with the
  fault named, never a dropped connection.
- **The actor.** Every mutation is journalled with the login that made it
  (`actor=<login>`); a seat assigned by the collector itself is `actor=floor`.

## The pages: `/`, `/phone/`, and every old address (doc 09 §7.4)

The world is the floor (M10): the front serves it at `/`, the phone app at
`/phone/`, and redirects every address the Call and the Cell had. The page
tree is `fleet-floor/` itself (`CREW_FLOOR_WORLD_DIR` overrides it); it also
holds the collector, the tests and the sources, so what is served from it is an
allowlist, never a directory.

| path (GET, HEAD) | answer |
| --- | --- |
| `/`, `/index.html` | the world page (`index.html`), `text/html; charset=utf-8`, `Cache-Control: no-store`, `Content-Security-Policy: default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; connect-src 'self'; worker-src blob:`. On a host with no fleet yet (#831) too: the page opens in its builder (the lobby is gone). `503` with a sentence when the page is not built |
| `/assets/manifest.json` | `application/json`, `no-store` |
| `/assets/<name>` | only a name `manifest.json` lists (`{"assets": {name: …}}` or `{"assets": [{"name"}…]}`); with no manifest, any file of a known type in `assets/`. `Cache-Control: private, max-age=31536000, immutable`: the build names assets by content |
| `/vendor/three/<file>` | the vendored three.js and its loaders, immutable; nothing else under `vendor/` |
| `/phone` | `301` to `/phone/` |
| `/phone/`, `/phone/index.html` | the phone app (`phone/index.html`), with the page's headers and CSP; `503` when not built |
| `/world`, `/world/`, `/world/<rest>` | `301` to `/`, `/`, `/<rest>` (the preview's address; the query kept) |
| `/f/<id>/world…` | `302` to `/…`: the world is the host's |
| `/f/<id>` | `301` to `/f/<id>/`, as before |
| `/f/<id>/`, `/f/<id>/index.html` | `302` to `/?fleet=<id>`, for any valid id (a fleet that is gone is the page's to say). The `Location` carries **no fragment**, so the browser keeps the old address's own: `/f/site/#/m/site-builder/logs` lands on `/?fleet=site#/m/site-builder/logs`, and the page's first script routes it (a phone on to `/phone/`) |
| `/f/<id>/api/…`, `/api/…` | unchanged |
| anything else under the tree (`/server/…`, `/test/…`, `/src/…`, `/build.sh`, `/dev/…`) | `404` |

Every page and asset answer carries `X-Content-Type-Options: nosniff`,
`X-Frame-Options: DENY` and `Referrer-Policy: no-referrer`. Types: `.html`,
`.js` (`text/javascript`), `.json`, `.css`, `.webp`, `.png`, `.jpg`, `.ktx2`,
`.glb` (`model/gltf-binary`), `.bin`, `.wasm`, `.txt`; any other extension is
`404`. A path with `..`, `.`, an empty segment, a dotfile, an encoded slash, a
subdirectory, a directory, or a link that resolves outside the tree is `404`.
`HEAD` answers the headers with no body. A fleet's child floor serves none of
these (its `/` is reached only through the front, which redirects it).

The hash routes of the retired pages (`#/m/<box>[/<tab>]`, `#/member/<box>`,
`#/members`, `#/repositories`, `#/credentials`, `#/host`, `#/jobs`) never reach
the server; the world page's first script maps them (doc 09 §7.4).

## The layout: `GET /api/world`, `PUT /api/world`

Stored at `<data dir>/world/world.json` (`CREW_DATA_DIR`, else `service.conf`'s,
else the service default), mode `0640`, written atomically (temp file, fsync,
rename). Made on the first read: version 1, a random 31-bit seed, no
buildings, the biome from `service.conf`'s `WORLD_BIOME` (default `dust`; an
unknown name is `dust`, and `note` says so).

`GET` →
```json
{"world": {"version": 1, "seed": 1234567, "biome": "dust",
           "buildings": [{"type": "planner", "fleet": "planner", "x": 0, "z": 32, "rot": 0,
                          "color": "#ffb050", "built_at": "2026-12-05T10:00:00Z"},
                         {"type": "crew", "fleet": "site", "x": -26, "z": -8, "rot": 90,
                          "color": "#ff2457", "build": 0.0}],
           "seats": {"site": {"site-triage": "desk", "site-builder": 1}}},
 "etag": "<sha256 of the file>", "note": ""}
```

`PUT {"etag": "<the one read>", "world": {...}}` →
`200 {"ok": true, "world": <as stored>, "etag": "<new>", "changed": "<one line>"}`.

- `type` is `planner`, `sentinel`, `mechanic` or `crew`. A crew building names
  its `fleet` (`zone` is read as `fleet`); a host building's `fleet` is its type.
- `x`, `z` in metres, `rot` snapped to 0/90/180/270. `color` is `"#rrggbb"`; an
  integer is converted, and a crew building with none takes the first palette
  colour no other building wears. A host building wears its chair's colour.
- `build`, when present, is construction progress in `[0, 1)`; the page drops
  it when the building is finished.
- `seats` is `{fleet: {box: "desk" | 1..9}}` (`0` is read as `"desk"`).

Refusals, `400` unless said:

| rule | error names |
| --- | --- |
| the body is not `{"world", "etag"}` | the body's shape |
| `etag` is not the stored file's | `409`, with the current `etag` |
| V1 the version is newer than this collector reads | `newer` |
| V2 an unknown `type` or key (`staff`: staffing is the crew's, read live) | the key |
| V3 a footprint (its whole polygon, turned) leaves the 150 m terrain | `out of the terrain` |
| V4 a crew building for a fleet the host does not have — unless it is stored unchanged (an orphan the page shows as one) | `no fleet called <id>` |
| V5 two buildings for one key | `two buildings for <key>` |
| V6 two footprints closer than 1 m | `overlap` |
| V7 a crew before the mechanic, the mechanic before the sentinel, the sentinel before the planner | `the build order is planner, sentinel, mechanic, then crews` |
| a host chair placed as a crew building | `host chair` |
| a biome other than the stored one | `WORLD_BIOME` |
| a seed that is not a uint32, a `build` outside `[0, 1)` | the field |
| a seat outside `desk`/1..9, or two members on one seat | the seat |

Each write is a line in `<data dir>/world/.world-journal.log`:
`<iso> actor=<login> <what changed>`.

## The state: `GET /api/world/state`

One read for the whole page, cached 2 s (`?fresh=1` reads again and waits for
the slow sections). Every fleet's snapshot is read concurrently; a fleet whose
floor does not answer is served from its last good read with `stale: true`.

```json
{"live": true, "generated": "<iso>", "version": "0.1.4-rc33-dev",
 "host": {"name": "<hostname>", "room": "<crew host's host block>"},
 "fleets": [{"id": "site", "chair": "", "repos": ["acme/site"], "repo_error": "",
             "schedule": "on", "url": "/f/site/", "home": true, "stale": false, "error": "",
             "generated": "<iso>", "members": 3, "seats_used": 3, "overflow": [],
             "placed": true, "building": {<the layout's building>},
             "units": [<the fleet's /api/fleet unit, plus the fields below>]}],
 "chairs": {"planner": {"fleet": "planner", "present": true, "member": "planner",
                        "staffed": true, "behaviour": "idle", "placed": true}, "sentinel": {...}, "mechanic": {...}},
 "orphans": [<crew buildings whose fleet is gone>],
 "job": {"current": null | {"id", "fleet", "verb", "box", "plan", "argv", "started", "step",
                            "actor", "elapsed", "last", "running"}},
 "interval": 60, "ping_interval": 30,
 "world": {"version": 1, "seed": 1234567, "biome": "dust", "etag": "<sha256>", "note": ""},
 "biome": "dust", "seed": 1234567, "seats": {<the layout's seats>},
 "capacity": <GET /api/host>, "pressure": <GET /api/pressure>, "spend": <GET /api/spend>,
 "policy": <GET /api/policy>, "sched": <policy.sched>, "needs": <GET /api/queue>,
 "train": <GET /api/world/train>, "activity": [<the 50 newest activity items>],
 "sections": {"needs": {"at": "<iso>", "error": ""}, "pressure": {...}, "spend": {...}, "policy": {...}, "host": {...}}}
```

A section (`capacity`, `pressure`, `spend`, `policy`, `needs`) is refreshed in
the background (needs 30 s, policy 30 s, host 20 s, pressure and spend 60 s);
until its first read it is `null`, and a failed read keeps the last good one
with the failure in `sections.<name>.error`.

Each unit carries, beside the `/api/fleet` unit's fields:

| field | value |
| --- | --- |
| `fleet` | its fleet's id |
| `role` | `triage`, `builder`, `reviewer` in a project fleet; the chair in a chair fleet; `null` when the line names none, several (`multi-role`) or a role the fleet kind does not take (`unknown-role`) |
| `role_error` | `""`, `multi-role` or `unknown-role` |
| `roles` | every role the line names |
| `behaviour` | `working`, `idle`, `asleep`, `held`, `silent`, `training`, or `""` when there is no droid (not hired) |
| `plate` | the word on its plate: `STUCK`, `LIMITED`, `LOGIN NEEDED`, `PAUSED`, `DISARMED`, `STOPPED`, `OFF DUTY`, `SILENT`, `UNREACHABLE`, `LAST SEEN`, `WAITING ON A HUMAN`, `SUPPRESSED`, `NOT CREATED`, `TRAINING · <phase>`, or `""` |
| `hp` | 5–100 (silent 5, stuck 50, held 60, asleep 85, idle 95, working 100; less 5 per aborted session in 24 h, less 10 for a failing ping not yet wedged; floor 5), `null` with no droid |
| `seat` | `"desk"`, 1–9, or `null` (a chair's member, or a member past the ninth: listed in the fleet's `overflow`) |

Seats are assigned the first time the state sees a member: the first triage
at the desk, every other member at the lowest free cubicle; a member gone from
the roster loses its seat. The assignment is a layout write (`actor=floor`,
`seats at first sight`), so the etag moves.

## Activity: `GET /api/world/activity[?since=<cursor>]`

`{"items": [{"at": "<iso>", "source": "world|jobs|roster|registry|credentials|sentinel|session",
"fleet": "<id>", "box": "<box>", "text": "<one line>", "level": "info|bad"}], "cursor": "<newest at>"}`,
newest first, at most 200. Merged from the host jobs journal, the world
journal, each fleet's jobs, roster, registry and credentials journals, the
sentinel's log and the members' sessions. `since` answers only what is newer.

## Training: `/api/world/train`

`GET` → `{"queue": [<item>], "stopped": null | <item>, "done": [<the last trained items>]}`

An item: `{"id": "t-<hex>", "fleet", "role", "agent", "model", "size", "pool",
"box", "seat", "actor", "at", "phase", "place", "job", "last", "elapsed",
"error"}`. `place` is its position (0 runs). Phases, in order: `queued`,
`roster saved`, `planned`, `creating`, `setting up and hiring`, `trained`;
`failed` when it stopped the queue.

`POST {"fleet", "role", "agent", "model"?, "size"? (s|m|l|xl), "box"?, "pool"?: "gh:<login>,agent:<name>"}`
→ `202 {"ok": true, "item"}`. Enqueuing is the operator's confirmation: the
collector runs the plan and confirms it itself. Refused (`400`): an unknown
fleet; a role the building does not train (a room: triage, builder, reviewer;
a chair's building: its chair); an unknown agent or model; a bad size or pool;
the building not placed or under construction; ten seats taken; a second
triage; a chair already staffed; a box name invalid or taken.

The queue runs one item at a time, in order, each through the host's one job
slot (a held slot is waited on, `last` says so):

1. a room: the roster line is appended (`roster-set` with its etag); a chair: `crew <chair> init` (a host job);
2. `crew up <box> --dry-run` (the plan), then `crew up <box>` confirming it;
3. pool entries named are assigned;
4. `trained`: the item moves to `done`.

A step that fails stops the queue on that item (`stopped`), and Needs you
lists it (`source: "world"`, `kind: "training"`, `actions: ["retry", "remove"]`).

- `DELETE /api/world/train/<id>` (or `POST …/<id>/cancel`): refunds a queued
  item, or the item a stopped queue stopped on: its seat is freed and a roster
  line it added is taken back out → `200 {"ok": true, "refunded": "<box>"}`. An
  item being created is `409`; an unknown id `404`.
- `POST /api/world/train/<id>/retry` `{}`: restarts the stopped queue at that
  item → `200`; `409` if the queue is not stopped on it.

## New room: `POST /api/world/rooms`

`{"repo": "owner/name", "id"?: "<fleet id>", "at": {"x", "z", "rot"?}}` →
`200 {"ok": true, "id", "url": "/f/<id>/", "etag"}`. The id defaults to the
repository's name, lower-cased (`_` → `-`, a leading digit dropped). The lot is
validated before anything is made; then `crew init --fleet <id> --repo <repo>`
runs under the job slot, and the building is placed with `build: 0`.
Refused: a malformed repo or id, a reserved id (`planner`, `sentinel`,
`mechanic`, `default`) `400`; a fleet that exists, or a repository
another fleet works, `409`; a lot that fails the layout's rules `400`.

## Discharge: `POST /api/world/discharge`

`{"fleet", "box", "confirm": "<the box's name>"}` → `200 {"ok": true, "results"}`.
Runs `crew --fleet <id> box rm <box> --yes` as a host job (the CLI unhires,
stops and deletes the box, drops its roster line, overrides, logouts and
staging, journalled) and frees its seat. Refused: an unknown fleet `404`; a box
off its roster or a wrong `confirm` `400`; an action in flight on the box, the
job slot held, or the box in the training queue `409`; the CLI failing `500`
with its last line.

## Demolish: `POST /api/world/demolish`

`{"fleet", "confirm": "<the fleet's id>"}` → `200 {"ok": true, "results", "etag"}`.
Runs `crew box rm` for each member, then `crew fleet rm <id> --yes` (`--chair`
for a chair), as one host job; the fleet's child floor stops, its building and
seats are razed. Host buildings come down in reverse build order: the
mechanic, then the sentinel, then the planner (`409` otherwise). Refused: an
unknown fleet `404`; a wrong `confirm` `400`; the slot held, an action in
flight, or training queued for it `409`; the CLI failing `500`.

## Host commands: `POST /api/world/command`

`{"action": "start-all" | "stop-all" | "wake-silent", "include_chairs"?: true, "force"?: false}`
→ `200 {"ok": true, "action", "results": [{"fleet", "chair", "status", "ok", "result"}]}`,
or `207` with the same body when some fleet failed. Each fleet in turn, chairs
first (planner, sentinel, mechanic), through that fleet's own `/api/command`.

## Host jobs: `POST /api/jobs`

The same route and job slot as a fleet's jobs, with three verbs the front
alone runs (a child: `400`):

- `{"verb": "up-all", "plan": true}` → one job running `crew --fleet <id> up
  --dry-run` for every fleet, chairs first; then `{"verb": "up-all", "confirm":
  "<plan id>"}` runs `crew --fleet <id> up` for each, stopping at the first
  failure. A confirm with no plan, a failed or stale plan (15 minutes), or a host
  whose fleets or rosters changed since is `409`.
- `{"verb": "down-all", "plan": true}` lists what would stop; the confirm runs
  `crew --fleet <id> down` for each. `force` must match the plan's.
- `{"verb": "chair-init", "chair", "agent", "size"?, "name"?, "repo"?, "login"? (planner only)}`
  runs `crew <chair> init …`; a staffed chair is `400`.

`GET /api/jobs` on the front merges the host's recent jobs with the home
fleet's, and `verbs` lists both; `?id=<job>` finds a job in either. The job
slot's `current` carries `last` (the line it last printed) and `running: true`
beside its `step`.

## Needs you: `POST /api/queue/reject`

`{"source": "planner" | "mechanic" | "sentinel", "ref": <"P-<n>" | issue number | finding id>, "reason"?: "<text>"}`
→ `200 {"ok": true, ...}`. A planner proposal (#1042) is dismissed in the host
store with the reason, which its next wake reads; a mechanic
remedy `rejected` and `done`; each gets a comment (`Rejected by <login>:
<reason>`) and is closed as not planned, through the engine's App. A sentinel
finding is dismissed until it clears. Journalled in the engine's
`journal.log`. Refused: an unknown source, or a ref of the wrong kind, `400`;
no planner or mechanic on the host, or no App to write with, `400`. `crew queue
reject <source> <ref> [--reason <text>]` is the same from the CLI. Planner and
mechanic items in `GET /api/queue` now offer `actions: ["approve", "reject"]`;
training items (`source: "world"`) offer `["retry", "remove"]`.

## The planner's proposals and requests (#1042)

A planner proposal in `GET /api/queue` is `source: "planner"`, `ref: "P-<n>"`,
`kind` and `class` its action class (`priority`, `comment`, `block` or
`escalation`), `state` (`proposed`; `failed` when applying it did not
work: approving it again retries; `approved` when its apply never finished,
15 minutes on: approving it again retries), `untrusted: true` with `title`
and `detail` the planner's words. The `ref` is a string: send it back as
it came. While the planner box runs (`PLANNER_SERVICE_BOX` unset) its
proposals are listed too, `kind: "proposal"` and `ref` the issue's number,
and approve and reject label that issue as before. `POST /api/queue/approve`
`{"source": "planner", "ref": "P-<n>"}` applies it at once as the engine's
App: `200 {"ok": true, "state": "applied"}`, or `400` with why, the card left
`failed`. `POST /api/planner/request` `{"text": "<at most 2000 characters>"}`
stores an operator's request for the planner's next wake: `200 {"ok": true,
"ref": "R-<n>"}`; empty, too long or holding a control character, `400`.
`GET /api/queue` also carries `planner_left_as_is`: the escalations the
planner left as is in the last 7 days (`escalation`, `ref` "D-<n>", `at`,
`why`, `url`; `untrusted: true`), shown under the list, never a card.
Every write of Needs you (`/api/queue/approve`, `/dismiss`, `/reject`,
`/answer`) and `/api/planner/request` is the world's door: JSON and
`X-Crew-Floor: 1` only, never cross-site (`403`).

## Needs you: asks, `POST /api/queue/answer`

A judgment role's open question (#1016, floor/ask.py) is an item of
`GET /api/queue` with `source: "ask"`, `ref: "<box>:<message id>"`,
`actions: ["answer"]`, `title` (the question), `from`, `fleet`, `roles`,
`expired` (past its `expires` with no default, so still open) and `ask`:
`{context, question, options: [{id, label, consequence}], recommended, why,
ref?, repo?, expires?, default?}`. Everything under `ask`, and `title`, is the
member's text: `untrusted: true` says so, `untrusted_fields` names them, and
whatever draws them escapes them (`markdown` is the same ask already fenced
for a comment or a thread). A member holds at most 5 open asks; one more is
refused with a reply and never listed; an ask is listed only once admitted
(its member told `open`). `POST /api/queue/dismiss` on an ask's ref is `400`
(it is answered, not dismissed; or it was already answered).

`{"ref", "fleet"?, "option": "<id>"}` or `{"ref", "fleet"?, "text": "<the
operator's words, at most 1000 characters, and the whole answer at most 2048
bytes of UTF-8>"}` → `200 {"ok": true, "answer": {option, text, by, at,
how}}`; `fleet` is the item's, naming the store the ask is in; the answer is appended to the event log and delivered to the member's
`inbox/new/<id>.answer`. `503` when the ask's store cannot be opened (newer than this crew), `409`
when it was answered first (by a person, or by
its default at expiry: `answer` says which), `404` for no such ask, `400` for
an option it does not offer, both or neither of option and text, or text too
long. `crew queue answer <box>:<id> (--option <id> | --text <words>)` is the
same from the CLI.

## The CLI

| verb | does |
| --- | --- |
| `crew box rm <box> [--logout] [--yes]` | discharges a member, on whichever fleet's roster names it; asks first on a terminal, refuses (exit 2) without one unless `--yes` |
| `crew fleet rm <id> [--chair] [--yes]` | deletes an empty fleet; refused while its roster names a member or a job holds it; a chair needs `--chair`, last built first |
| `crew queue [--json]`, `crew queue reject …`, `crew queue answer …` | Needs you, its reject, and an ask's answer |
| `crew init --fleet <id> --repo <owner/repo>` | a fleet that works that one repository |

## Fixture changes needed

The fixture (`fleet-floor/test/fixtures/world-state.json`) is the frontend's;
these are where the live answer differs from it, for its owner to take:

1. `"/api/world/state".job.current.started` is an ISO string in the fixture; the
   live record (as `/api/jobs`'s) has it as epoch seconds (a number). `step` is
   present live beside `last`; `plan`, `argv` and `actor` are also live.
   `"/api/jobs".current` differs the same way.
2. The live state carries more than the fixture: per fleet `repo_error`,
   `home`, `generated`, `members`, `seats_used`, `overflow`, `placed`,
   `building`; per unit `behaviour`, `plate`, `hp`, `seat`; at the top
   `chairs`, `orphans`, `world`, `biome`, `seed`, `seats`, `capacity`,
   `pressure`, `spend`, `policy`, `sched`, `needs`, `train`, `activity`,
   `sections`. The page may read these instead of fetching each section.
3. `"/api/world"` live adds `note` beside `world` and `etag`; host buildings
   carry the chair's `color`.
4. `"/api/world/train"` live adds `stopped` and `done` beside `queue`, and an
   item adds `pool` and `error`.
5. The fixture's seed (4106040100) is a valid uint32 and is accepted; a seed the
   collector makes is below 2^31.
6. Planner and mechanic items in `"/api/queue"` now carry `actions: ["approve", "reject"]`.

`world.sh` checks every fixture key is live with the same type, except
`job.current` (null on an idle test host). Maps keyed by an id (`seats`, a
fleet's seats, `spend.daily[].by_fleet`, `chairs`, `sections`, …) are read as
maps: each live entry is held to the fixture's first entry's shape, whatever
its key. A seat is `"desk" | 1..9` (or `null`). A section the test host's CLI
cannot read answers its endpoint's own failure form, `{"error": "…"}`, and is
not compared (its keys are the CLI's, held by the CLI's suites).

## Decisions

| # | question | A | B | taken, and why |
| --- | --- | --- | --- | --- |
| 1 | Where the one-repository and one-role rules apply | every fleet definition, fixtures included | the host's indexed project fleets only (not chairs, not a `CREW_CONFIG_DIR` outside the index) | **B**: the world draws only indexed fleets, and the existing registry and roster suites define fixture fleets with several repositories and two-role lines on purpose; the CLI mirrors it |
| 2 | Who assigns a member's seat | the page, writing the layout | the collector, at first sight, persisted as `actor=floor` | **B**: two tabs never race to seat one member, and a member created from the CLI is seated without a page open |
| 3 | What Remove refunds | a queued item only | a queued item, or the one a stopped queue stopped on | **B**: a failed item would otherwise sit at the head for ever; a started one is still refused (`409`) |
| 4 | Discharge and demolish | a background job the page polls | synchronous, inside the job slot | **B**: each is short (a delete, not a create), its answer is its result, and it still holds the slot so nothing runs beside it |
| 5 | The host verbs' route | new `/api/world/jobs` | the existing `/api/jobs`, with `up-all`, `down-all`, `chair-init` | **B**: one job slot, one job bar, one `?id=` lookup for every job on the host |
| 6 | `job.current.started` | ISO string, as the fixture | epoch seconds, as `/api/jobs` has always answered | **B**: the floor's page reads the number; `last` and `running` were added so the world page needs no other change |
| 7 | Colours | integers | `"#rrggbb"` strings | **B**: what the page and the fixture use; an integer sent is converted |
| 8 | Where the layout lives | the home fleet's store | `<data dir>/world/` | **B**: the world is the host's, and outlives any one fleet |
| 9 | The asset allowlist | only the manifest; nothing without one | the manifest when the build wrote one; any file of a known type under `assets/` before it | **B**: a page under development serves; a built page serves only what it shipped |
| 10 | The world routes inside a child floor | proxied to the front | `404` | **B**: a child holds one fleet by design (#814); the world is the front's |
| 11 | Where an old fleet page (`/f/<id>/`) lands | `/#/b/<id>`, the building in the `Location`'s fragment | `/?fleet=<id>`, no fragment | **B**: a `Location` with a fragment replaces the old address's own, so `/f/<id>/#/m/<box>/<tab>` would lose the member; with none the browser keeps it, and the page's shim reads the fleet from the query and the member from the hash |
| 12 | The models' meshopt compression | A: decoded at vendor time (`dev/world/demesh.cjs`), the CSP without `'wasm-unsafe-eval'` | B: shipped compressed, the collector adds `'wasm-unsafe-eval'` to `script-src` | **A**: the floor's page holds operator controls, and a CSP that compiles no WebAssembly is one less thing to trust; the cost is a first load of 5.4 MB rather than 2.8 MB, once, over the operator's own network, after which Cache Storage keeps it (`fleetworld-<ver>`) |
| 13 | What the static root serves now that it is `fleet-floor/` | everything of a known type | an allowlist: `index.html`, `phone/index.html`, the manifest's assets, `vendor/three/` | **B**: the tree holds the collector, its tests and the sources |
| 14 | A host with no fleet (#831) | the lobby page | the world in its builder | **B**: doc 09 §7.4; the lobby is removed |
