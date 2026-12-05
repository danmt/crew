# 10: Implementation plan

An end-to-end plan for building Fleet World inside crew, as ordered milestones. Each milestone gives its scope, the files to create or touch, acceptance criteria, and the tests and drills to add. The plan follows crew's conventions: `AGENTS.md` → `.ceremony/AGENTS.md`, `CONTRIBUTING.md`, the review panel, `scope:*` labels, `changelog.d/` fragments and the drill.

**Parent issue: heavy-duty/crew#932** (concept, `blocked`). Its dependency #930 closed with PR #931. Doc 09 §0 maps #932's rulings to this spec, lists what the prototype has since superseded, and gives the disposition of #932's "Blocked on" and "Open" items. This plan turns those into milestones (M0, M1, M4, M10). Every open question was decided by the product owner on 2026-12-05 (§6; doc 09 §11).

Keywords: **MUST**, **SHOULD** and **MAY** follow RFC 2119. Doc numbers refer to this spec folder: 01 overview, 02 world and biome, 03 buildings, 04 droids and assets, 05 behaviour and portrait, 06 data model and persistence, 07 performance, 08 HUD, 09 crew integration.

---

## 1. Principles

1. **Rebuild cleanly from the spec. Do not port the patch chain.** `fleet-world/reference/fleet/` is a single-file prototype that grew through 30 `patch*.py` string surgeries over `orig.html` (`reference/fleet/build.sh` replays them). It is evidence of what the product owner approved, not a codebase.
   - The implementation MUST NOT run, vendor or translate those patches.
   - It MUST NOT copy the built `index.html` script wholesale.
   - It MAY lift small, self-contained pieces (a shader snippet, the footprint polygons in `HL`, the seat layout in `LAYOUT`, the building animation functions in `reference/fleet/bldanim.js`) when the PR names their origin and they are rewritten to the spec's names (planner, not `lead`; `fleet`, not `zone`; `role`, not vendor).
   - When the spec and the prototype disagree, the spec wins. When the spec is silent, the prototype's behaviour is the reference, and the PR MUST say so.
2. **The role picks the droid.** Fleet World is role-based. Today's Call and Cell draw vendor units (`fleet-floor/README.md`, "The four vendors render as distinct units"), and `shared/docs/roles.md:19,22` describe vendor colours. Fleet World **replaces** the Call and Cell (Q2, decided 2026-12-05), so that art is retired in M10, not reconciled. Until M10, no milestone edits the old views except to remove them. M4 tests the role rule.
3. **No LIVE simulation.** Every LIVE pixel comes from a collector endpoint (doc 09 §1). The demo simulator lives in one file (`src/demo.js`) that LIVE mode never loads.
4. **One decision, made once.** Verdicts are served by the collector (`hired`, `ping.wedged`, `status`, and the proposed `role` and `hp`). The page reads them and never recombines them (the floor's #486 doctrine).
5. **Small PRs, one issue each.** Each milestone is one issue minted by triage and, normally, one PR (`.ceremony/BUILDER.md`: "an ordered chain of PRs — normally one"). A milestone that is too big for one review becomes a chain, and each PR in the chain stays green.

---

## 2. Process conventions (every milestone)

| Convention | Rule | Source |
|---|---|---|
| Issues | Only triage mints issues. This plan starts as a **Discussion** citing #932. Triage converges it into an epic plus one issue per milestone, each with `scope:` and type labels. Builders MUST NOT open issues. | `.ceremony/AGENTS.md`, CONTRIBUTING "Issues" |
| Roles | A builder builds, a reviewer reviews, and neither does the other's job in one session. | `.ceremony/AGENTS.md` |
| Branch and title | `<type>/<issue>-<slug>` from a fork (for example `feat/1001-world-state`). Conventional title (`feat:`, `fix:`, `docs:`, `ci:`, `chore:`). | CONTRIBUTING, "The PR loop" |
| Review panel | Resolved from `.github/labels.conf` (`panel=` or `panel[<login>]=`). Required verdicts are the panel minus the author. The maintainer merges. | CONTRIBUTING §2 |
| Scope labels | `scope:fleet-floor` for everything under `fleet-floor/**` (labeler, `.github/labeler.yml:43-45`). Add `scope:cli` for `cli/crew` (M1 one-role and one-repository rules, M6 `crew queue reject`, M7, M8 `crew box rm` and `crew fleet rm`), `scope:duty` for `shared/lib` (M1, M8), `scope:drill` for `drill/` (M9, M10), `scope:docs` for `shared/docs/` and READMEs (M10, M11), and `scope:ci` for workflow changes. | `.github/labels.conf:5-17` |
| Scope coverage | Every new directory MUST match a labeler row in the **same** PR that adds it. `fleet-floor/world/**` is already covered by `fleet-floor/**`. The spec folder `fleet-world/` is **not** covered: the PR that lands this spec MUST add a row (suggested: `fleet-world/**` under `scope:docs`) or an entry in `.github/scope-coverage.allow` with its reason. | CONTRIBUTING §4, `scope-coverage.yml` |
| Changelog | Every behaviour change writes `changelog.d/<issue>.md`, with entries under `### Added`, `### Changed`, `### Fixed` or `### Removed`. One line per user-visible change. Lead with the surface. Cite `(#N)`. Respect the per-entry cap in `.ceremony/BUILDER.md`. Never edit `CHANGELOG.md`. | CONTRIBUTING "Changelog entries" |
| Version | Never hand-edit `VERSION` (`0.1.4-rc32-dev` today). The release ceremony stamps and re-arms it. A milestone that touches `cli/crew` or `shared/lib` changes the engine and is subject to the release window's drill rules (`drills/README.md`, "Adapting the drill to the window"). Milestones confined to `fleet-floor/` and docs fold into the next candidate, as #931 did. | CONTRIBUTING "Releasing", #931 "Restart rule" |
| Checks | `ci-floor.yml` (floor parts plus the built-page freshness check), `ci-shell.yml` (engine suites, for `cli/` and `shared/`), `release-guards.yml`, `scope-coverage.yml`. CI does not run on drafts. Marking a PR ready runs them. | CONTRIBUTING §4 |
| Test parts | New floor tests register in `fleet-floor/test/run.sh`'s parts and in `fleet-floor/test/parts.map`. A new walk MUST be named in `fleet-floor/README.md` (`cli.sh`'s docs check greps for `test/<name>.js`). Browser tests skip loudly locally and MUST fail in CI when the browser is missing (`FLOOR_TEST_REQUIRE_BROWSER=1`). | `fleet-floor/README.md`, "Tests"; `parts.map` header |
| Evidence | A UI PR attaches screenshots from the visual QA protocol (§4) on an evidence branch, as #931 did. | #931 |
| No infrastructure from agents | Builders MUST NOT run `box setup-host`, `box teardown-host` or the drill from inside a box. The drill is the operator's real-host gate before a release handoff. | user rules; CONTRIBUTING "Releasing" |

---

## 3. Milestones

The order is a dependency order. M2 and M3 MAY overlap with M1 once M1's endpoint shapes are merged, and M5 and M6 MAY interleave. **Each milestone ends green and shippable.** From M2 to M9 the world is a preview at `/world/` beside the unchanged Call. M10 makes it the floor.

### M0: Governance and unblocking

**Scope.** Convert this spec into the board's state, and clear #932's blockers.

- Open a **Discussion** "Fleet World: implementation plan (spec on `fleet-world-spec`)" that links #932 and this folder. Triage converges it into:
  - an **epic** (child of #932) with M1 to M11 as issues;
  - **"One fleet, one repository"**: #932's first blocker, which "needs its own issue" (doc 09 G21; decided: enforced);
  - **"floor: mutating routes accept cross-site form posts"**: the CSRF finding (doc 09 §8.2, G19), as its own issue, never folded silently into a world PR;
  - **"One role per member"** (Q3; the roster refusal and the legacy report), which MAY fold into M1;
  - **"crew box rm and crew fleet rm"** (Q6, Q8; G6, G25), for M8;
  - **"crew queue reject"** (Q7; G13), for M6;
  - **"floor: retire the Call and Cell for Fleet World"** (Q2; G26), the M10 migration, marked BREAKING;
  - **"roles.md: droids are role-based"** (G20), which folds into M10.
- The `blocked` label on #932 is a human's to lift (CONTRIBUTING, "Labels — who sets what"). It SHOULD come off once the epic exists, since #930 and #931 have landed and the models exist.
- Every doc 09 §11 question is **decided** (product owner, 2026-12-05). The Discussion records them, and triage carries them into the issues' acceptance criteria.
- The PR that lands this spec folder (docs only) adds the scope row for `fleet-world/**`.

**Files.** `.github/labeler.yml` (or `.github/scope-coverage.allow`) and `fleet-world/spec/*` only.

**Acceptance.** The epic and its issues exist with scope labels. The CSRF issue exists. The decisions of 2026-12-05 are recorded in the Discussion. `scope-coverage` is green on the spec PR.

**Tests.** None, beyond `scope-coverage` and `release-guards` on the docs PR.

### M1: Collector data contract (read side) and the layout store

**Scope.** Everything the page reads, before any page exists: doc 09 G1, G2, G3, G18, G21 (enforcement), G24 (optional now). G22 is not needed: seats are fixed at 10.

- Unit record: add `role`, `role_error`, `roles` and `fleet` (doc 09 §4.7). The role decision lives in `units.py` beside `health_status()` (`units.py:867`) as `droid_role(roles, fleet_kind)`, which returns the single role, or `null` with `role_error` set. There is no heuristic. `unit_defaults()` (`units.py:674`) gains the keys.
- **One role per member** (Q3 = B): `roster_set` (`roster.py:455`) and the CLI's roster readers refuse a project-fleet line with more than one role, naming the line. `crew status` reports existing multi-role lines.
- `GET /api/world/state` (doc 09 §4.1): a new module `floor/world.py`, routed in `server.py:policy_route` style as host-level, built from the front's `self.fleet.get()` plus the children over `front.proxy` credentials, concurrently, with a per-child timeout and `stale` marking. It adds `host.name` and `repos[]` (seats are fixed at 10, so there is no `seats` field).
- `GET/PUT /api/world` plus `<data dir>/world/world.json`, etag, atomic write, `.world-journal.log` (doc 09 §4.2, §6). Validation is doc 06's schema, implemented server-side in Python (the page re-validates).
- **One fleet, one repository** (the #932 blocker), as its triage issue rules. The expected shape: `registry-set kind=work` on a project fleet refuses a second entry, `crew init --fleet <id> --repo <owner/repo>` writes it, and `crew status` names a project fleet with zero or several work entries. Chair fleets are exempt.
- Biome plumbing (doc 09 §6.2): `WORLD_BIOME` read from `service.conf`, default `dust`, copied into a new `world.json`. `crew service setup --biome` MAY wait for the biome feature, but the read path and the PUT refusal of a changed biome land here.
- Measure child-floor cost: RSS and threads per child with 4 and 10 fleets on the stub. Record the numbers in the PR body and the README.

**Files.** Touch `fleet-floor/server/floor/{units.py,server.py,front.py,roster.py,registry.py,__init__.py}` and `fleet-floor/README.md` (the route table). Create `fleet-floor/server/floor/world.py`. For the one-repo rule, touch `cli/crew` (`init_fleet`, around line 7706) and `fleet-floor/server/floor/registry.py`.

**Acceptance.**
- Every unit in `/api/fleet` and `/api/world/state` carries `role`, `role_error`, `roles` and `fleet`.
  - A legacy multi-role line yields `role: null`, `role_error: "multi-role"`. A line whose role is not a droid role yields `role_error: "unknown-role"`.
  - Saving a new multi-role line in a project fleet is refused, by the floor and by the CLI, with the line named.
  - **No code path reads `agent` to decide `role`.**
- `/api/world/state` answers within 1 s on the stub with 6 fleets, one of them a dead child (marked `stale`, with its last snapshot).
- `PUT /api/world` with a stale etag answers `409` and writes nothing. An invalid document answers `400` and writes nothing. A changed `biome` answers `400`. Every write is journalled with the actor.
- `world.json` is created on first GET with a random seed and the bootstrap biome, mode `0640`.
- A second work repository on a project fleet is refused by name. The existing multi-repo fleet fixture is reported, not broken.

**Tests.**
- `fleet-floor/test/world-state.py` (collector part): the aggregate, stale children and role derivation over a fixture with every role, a multi-role line and an unknown role.
- `fleet-floor/test/floor/world.sh` (collector, cli): the layout store's etag and validation, the journal and the file mode.
- Extend `test/fixtures/` with a multi-fleet host (planner, sentinel, mechanic and three project fleets) reused by every later milestone.
- Engine side: `shared/test/cli-fleets.sh` cases for the one-repository rule and the one-role refusal.
- `parts.map` rows for the new files.

**Changelog.** `### Added`: "The floor serves the whole host's fleets in one snapshot, each member with its role (#N)", and "The host keeps one world layout, shared by every operator (#N)". `### Changed`: "A project fleet works one repository (#N)"; "A roster line names one role (#N)".

### M2: The page shell, delivery and the in-app demo

**Scope.** The world exists as a **preview** at `/world/` (doc 09 §7.4, stage 1), loads, and shows the planet with demo buildings. No droids yet. The Call stays at `/` until M10.

- Create `fleet-floor/world/` (doc 09 §7.2): `build.sh`, `src/`, `index.html` (built, committed), `vendor/three/` (r146 exactly as the prototype: `three.min.js`, `GLTFLoader.js`, `SkeletonUtils.js`, `meshopt_decoder.js`, plus `LICENSE`, `VERSION` and `SHA256SUMS`), `assets/` (role-named, `manifest.json` with sha256s), and `README.md`. There is **no** standalone build (Q12).
- Convert the reference assets: the `*.json` glTF with `bin64` (`reference/fleet/m/`) becomes `.glb`, renamed by role (`c7_*` → reviewer, `grok_*` → triage, `codex_*` → builder, `leader_*` → planner; see doc 04's table). This is lossless: the conversion script lives in `fleet-floor/world/dev/` and is run once. Its output is committed.
- Collector routes: `GET /world/` and `GET /world/assets/<name>` (allowlisted from the manifest, immutable cache, `nosniff`, CSP, behind auth), and a `/f/<id>/world/` redirect (doc 09 §7.4).
- The mode switch (doc 09 §9): served with no `/api/world/state` (a development static server) or `?demo=1` → demo; `401` → unauthorized; live → LIVE (empty or not). Opened from `file://` → a notice to serve it with `crew floor`. `src/demo.js` holds the demo dataset in crew's field names, with members carrying `role` and `agent`.
- Loader, planet and biome (doc 02); the start screen (**Load demo host** / Build your own), where Load demo host in LIVE opens the sandbox that cannot write (doc 09 §9); home camera; the WebGL-unavailable notice (linking to the Call until M10, to `/phone/` after); phones handed to the Call's phone layout until M10, then to `/phone/` (#932: the phone is its own simple app); a **World (preview)** link in the lobby and the Call's command card (`W`).
- Assets ship in the installer payload (Q11 = A). Record the payload size of `dist/make-installer.sh`'s output before and after, in the PR body.

**Files.** Create `fleet-floor/world/**`. Touch `fleet-floor/server/floor/server.py` (routes), `fleet-floor/server/floor/lobby.html`, `fleet-floor/src/{app.js,body.html}` (the World link only), `fleet-floor/build.sh` (no change to the floor page's build beyond the link), `.github/workflows/ci-floor.yml` (world freshness check: run `fleet-floor/world/build.sh` and `git diff --exit-code fleet-floor/world/index.html fleet-floor/world/assets/manifest.json`), and `fleet-floor/test/parts.map`.

**Acceptance.**
- `crew floor` serves `/world/` behind auth. The page loads with **zero** requests to any origin other than the floor (asserted).
- Every asset hash matches the manifest. A tampered asset fails the build.
- The demo host reaches the start screen when served by a static server, and as a sandbox in LIVE. In the sandbox, every non-GET request is refused by the page (asserted). Opened from `file://`, the page shows the notice and does not spin.
- LIVE with no fleets shows the builder with only Planner HQ available.
- No string `cdn.` or `https://` in the built page's script sources (asserted).
- With WebGL disabled, the notice and its fallback link appear within 2 s.

**Tests.**
- `fleet-floor/test/world-page.js` (a new part, `world`, that needs WebGL): demo and LIVE boots, the LIVE sandbox's write refusal, request interception (fail on any external request), 401 handling, the phone redirect, the `file://` notice, and the WebGL-off notice.
- `test/cli.sh`: the `/world/` route is behind auth, and an asset outside the manifest returns `404`.
- ci-floor's browser step adds the swiftshader flags (§4.1).

**Changelog.** `### Added`: "A preview of Fleet World at `/world/`: the host's fleets as a settlement on a small planet, with a demo host (#N)".

### M3: Buildings and the world builder (layout only)

**Scope.** Doc 03 and doc 06 against the server layout store.

- Building kits: crew building v6, Planner HQ, Sentinel watch and Mechanic shop. Each has a closed exterior with personality and wear, and a cutaway interior. Footprints come from `HL` and `layout6.py` (reference).
- Placement ghost, minimum 1 m gap, rotation, the unlock order (Planner HQ → Sentinel watch → Mechanic shop → crew buildings), and the construction and demolition animations (presentational, with progress bars), from doc 03.
- **Locked building view** (supersedes #932's room selection; doc 09 §0.2): click → roof lift → frame → render alone. Esc, home or empty terrain closes it. One open at a time. Hover highlight and tooltips. The minimap shows footprints in role colours.
- Building status **closed / open / operating** from `/api/world/state` (doc 09 §3.3), and the closed "needs one repository" plate (G21).
- Unplaced fleets ("Not on the map" plus Place), orphan buildings (abandoned, Clear lot), Arrange automatically (LIVE), Load demo host (the sandbox in LIVE; the demo otherwise). Every layout edit by any operator login is journalled (Q13).
- Writes go through `PUT /api/world` with the etag. A `409` reloads and reapplies. Undo for 10 s.

**Files.** `fleet-floor/world/src/{buildings.js,builder.js,minimap.js,layout.js}` and `fleet-floor/world/assets/` (building kits).

**Acceptance.**
- A placed building survives a reload and appears in a second browser.
- Two tabs placing at once give one `409` and no lost building.
- The unlock order is enforced, and a refused placement says why.
- Opening a building compiles **no new shader program** (`renderer.info.programs.length` unchanged after warm-up; doc 07).
- A crew building with triage, builder and reviewer staffed reads **open**, and **operating** once any member works. A chair building without its chair reads **closed**.

**Tests.**
- `fleet-floor/test/world-builder.js`: place, persist, the conflict, the unlock order, orphan and unplaced handling.
- `world-status.js`: drive the stub through staffing changes and assert the status per building.
- Screenshots per §4.

**Changelog.** `### Added`: placing, constructing and opening buildings; building status from the fleet.

### M4: Droids and rooms

**Scope.** Doc 04 and doc 05 on live data. This milestone answers #932's open item on jitter.

- Role → droid model, paint and glow. Slot colours on the label, floor ring and cubicle wash only. Triage at the desk, the other roles in cubicles, all 10 seats (fixed), empty seats visible and clickable, and the overflow strip for a roster longer than 10 (doc 09 §3.2).
- The state mapping table (doc 09 §3.3) as one function `behaviourOf(unit, job)`, plus the stored, stopping and stale rules.
- **Poll to motion without jitter** (#932 open item): diff by `box`; a behaviour change becomes a walk (working → idle leaves the bench; idle → asleep walks to its pod; any → silent plays Death in place); no teleport after first load; a state flapping within one poll interval is debounced by one poll.
- Navigation, collisions and cubicle privacy (station standard: droids never enter another's cubicle or the office). Every Working clip at the 0.90 m bench.
- Seats persisted in `world.json.seats` (doc 09 §6.3).
- The health bar (doc 09 §3.7), with aborted sessions from `sessions[]`.
- Miniatures: stills cached per **(role, state)** (supersedes #932's per-vendor stills).
- The video-call portrait of the selected droid (supersedes #932's "live 3D portrait"; doc 05).

**Files.** `fleet-floor/world/src/{droids.js,behaviour.js,nav.js,portrait.js,health.js,minis.js}` and `fleet-floor/world/assets/` (role droids, bench, pods).

**Acceptance.**
- **Role-only rendering.** For a fixture where each member's `agent` is permuted across `claude`, `codex`, `grok`, `kimi` and an unknown operator profile, the scene graph signature (mesh names, materials, colours, active clip per droid) and the screenshots are **identical**. Changing `role` changes them.
- Every row of doc 09 §3.3 has a fixture and an asserted behaviour.
- No droid teleports across 50 random poll transitions. No droid ever stands inside another's cubicle.
- The health bar matches §3.7 for every fixture.
- Stress (§4.3) passes.

**Tests.**
- `fleet-floor/test/world-droids.js` (the role-only check, the state table, seats).
- `world-motion.js` (transitions, no teleport, debounce).
- `world-stress.js` (§4.3).
- Extend `test/stub-box` fixtures with a member per status (`working`, `stuck`, `idle`, `waiting`, `limited`, `suppressed`, `auth`, `silent`, `asleep`, `held`, `offline`/`stopped`, `offline`/wedged, stored, `hired: no`).

**Changelog.** `### Added`: "Every member is a droid chosen by its role, at its seat, moving with its state (#N)".

### M5: The HUD, read-only

**Scope.** Doc 08 plus doc 09 §3.5, with the sustainment endpoints.

- **The bottom console** (#932): it takes the selection's colour, and has three parts.
  - The map: cycle idle (`.`), cycle silent, jump to the last alert.
  - The selection screen: world; building (the crew as cards with still miniatures, state colour and hover highlight, seat pips, the training queue); member (portrait, HP bar, vitals, 24 h strip, conditions).
  - The command card: hotkeys, costs, and tooltips naming why a button is disabled.
- **Selection levels**: world → building (locked) → member. Esc goes up one level. Multi-selection by box-drag or Select the crew.
- Panels: **Needs you** (top of the dock, and its window), **Rooms**, **Activity**, **Host** (CPU, MEM, SEATS, POOL as in doc 09 §3.5).
- Windows: **Scheduler**, **Policy** (read), **Spend** (with account weekly limits from `/api/pressure`), **Jobs**, **Planner**, **Sentinel**, **Mechanic**. Each window is draggable and separate. The product owner rejected tabs inside one Host panel (station standard).
- **Help** (#932): a first-steps checklist that ticks itself from real state (a building placed, a member trained, a building opened, Needs you visited); a contextual hint line; tooltips on every command; hover tags on buildings and droids; a `?` overlay with every control and the state legend.
- Collector: `GET /api/world/activity` (G14), `GET /api/sentinel/diagnoses` (G10), `GET /api/mechanic/remedies` (G11), `cleared[]` on `/api/sentinel` (G12), `GET /api/world/boards` (G15), `by_role` in spend (G16), `plans[]` and `cross_repo[]` on `/api/planner` (G17). Each is cached as doc 09 states. Each MAY ship as its own small PR ahead of the page that reads it.
- Polling cadences exactly as doc 09 §5.1. Polls pause when hidden.

**Files.** `fleet-floor/world/src/{hud.js,console.js,windows.js,help.js,poll.js}`. Collector: `fleet-floor/server/floor/{world.py,sentinel.py,queue.py,planner.py,store.py}`. Docs: `fleet-floor/README.md` route table.

**Acceptance.**
- Every panel shows only served data in LIVE mode. Removing an endpoint from the stub shows that panel's "unavailable", never placeholder rows.
- Hostile text (the fixture's markup-in-log box) renders as text everywhere.
- Each window's poll stops when the window closes.
- The `?` overlay lists every command in the card. The checklist ticks from real events.

**Tests.**
- `fleet-floor/test/world-hud.js`: every panel against the multi-fleet fixture, the cadences (counting requests over a fake clock), hostile text, and endpoint-missing states.
- Python suites for each new endpoint (`test/world-activity.py`, `test/sustainment.py`).

**Changelog.** One entry per user-visible surface: the console, Needs you, Activity, the host bars, the windows, help.

### M6: Actions

**Scope.** Every non-builder action in doc 09 §3.6, with the confirm tiers and CSRF headers of doc 09 §8.2.

- Member: Pause, Resume, Restart (`mode` from `ping.wedged`), Stop, Start, Message (one at a time). Multi-selection: **Pause, Restart and Wake only** (#932). Room: Start, Stop, Wake. Chair: Restart.
- Needs you: Approve, and Dismiss on every item. Planner and mechanic items dismiss through the new reject verb (Q7 = B): `POST /api/queue/reject` in `queue.py` beside `dismiss` (`queue.py:118`), and the CLI verb `crew queue reject <source> <ref> [--reason]` with a read-only `crew queue [--json]` (doc 09 §4.5). Every reject is journalled with the actor.
- Host: **Start all**, **Stop all** (includes the three chairs; decided, Q9) via `POST /api/world/command`; **Up** and **Down** via job verbs `up-all`/`down-all` with a plan first; Policy edits through `POST /api/policy`.
- In-flight claims shown per #766/#900: a held control is disabled with its reason, and the step and seconds are shown.
- New mutating routes require `Content-Type: application/json` and `X-Crew-Floor: 1`, and reject `Sec-Fetch-Site: cross-site`. Existing routes wait for the M0 CSRF issue.

**Files.** `fleet-floor/world/src/actions.js`, `fleet-floor/server/floor/{world.py,jobs.py}` (`VERBS` gains `up-all` and `down-all`), `fleet-floor/README.md`.

**Acceptance.**
- Every action's request names the box or fleet the operator was looking at (the floor's walk assertion, applied to the world).
- A `409 busy` keeps the operator's input.
- Stop all leaves the chairs running unless they are ticked.
- A cross-site form post to any new route is refused, with nothing done.

**Tests.**
- `fleet-floor/test/world-actions.js` against the stub (each action, targeting, busy, confirm tiers).
- `test/concurrent-actions.py`: extend it for the host-wide command.
- `test/cli.sh`: the CSRF refusal on the new routes.

**Changelog.** `### Added`: acting on members, rooms and the host from the world; Up and Down across every fleet.

### M7: Training, New room and the chairs

**Scope.** #932's training ruling (`crew hire` from a room's command card, with a queue, costs and refunds) and founding a fleet. Doc 09 G7, G9, G23. (G22 is not needed: seats are fixed at 10.)

- `POST/GET/DELETE /api/world/train` with `train-queue.json`: validation (one of the 10 seats free, one triage, droid role, the cost fits), reservation, FIFO running at the job slot, the phases of doc 09 §5.3, and refund while queued.
- The training dialog: the role from the button (B/V/T); the agent as a text choice (the vendor, never visual); the model; the size with its cost chip; the box name; a pool entry. The cost is shown against the host room in the resource bar (doc 09 §3.6).
- **New room**: `POST /api/world/rooms` (`create_fleet` + `registry-set` of the **one** repository + layout insert; there is no seat-count field, rooms are fixed at 10).
- **Train a chair**: job verb `chair-init` (`crew <chair> init`), then the chair's `create` job. One per building, in unlock order.
- Training is done when the box is created, set up and hired (Q5 = A). The trained droid then stands at its seat as **held / LOGIN NEEDED** until a human logs it in. Login is not a training phase.
- The enqueue is the confirmation (Q15 = A). A stale or failed plan at the head **stops the queue** and raises a Needs you item (source `world`: Retry, Remove).

**Files.** `fleet-floor/server/floor/{world.py,jobs.py,front.py}`, `fleet-floor/world/src/{train.js,found.js}`, and `cli/crew` only if `chair_cmd` needs a non-interactive flag (it reads no stdin today).

**Acceptance.**
- Training a builder into a fleet on the stub queues it, runs roster-set, plan and create in order, shows the phases, and the droid appears at its reserved seat when `hired` turns `yes`.
- Two operators training at once never get the same seat.
- Cancel while queued refunds the seat and cost, and touches nothing in crew. Cancel after start is refused with the sentence.
- Training is refused, with the reason, at full seats, for a second triage, and when the cost does not fit.
- New room refuses a duplicate repository or id and a reserved id.
- A chair cannot be trained twice.

**Tests.**
- `fleet-floor/test/world-train.py` (the queue, reservation, refund, ordering, failure at each phase).
- `world-train.js` (the dialog, cost chips, disabled reasons, phases).
- `test/floor/world.sh` (New room, `chair-init`).
- Engine `shared/test/cli-fleets.sh` if `init --fleet --repo` lands here.

**Changelog.** `### Added`: training a member from a room, queued, with its cost and a refund while queued; founding a room for one repository (10 fixed seats); training the host's chairs.

### M8: Discharge and demolish

**Scope.** Doc 09 G6 and G25: discharge a member (its box deleted); demolish a crew building or a host building (its fleet deleted). Decisions Q6 and Q8 (2026-12-05).

- **CLI `crew box rm <box> [--logout]`** (new, `scope:cli`). It unhires the member if hired, stops the box, and deletes it and its snapshots through `box`, run as the `crew` account. It then removes everything belonging to the member: its roster line (journalled), its pool assignment, and its registry overrides (`repos.d/<box>.txt`, `notify-repos.d/<box>.txt`). It keeps the fleet store's rows (sessions, spend) as history. It refuses a box on no fleet's roster on this host, and a box that holds an action. It gets a row in the `CMDS` table (`cli/crew:734-776`) and its help.
- **CLI `crew fleet rm <id> [--chair]`** (new). It refuses while the roster still names a member, or while the fleet holds an action or a job. It **deletes** `fleets/<id>/` (Q6), stops the child floor, and journals the removal in the host job log. A chair id requires `--chair` and is refused out of reverse build order (Q8: the Mechanic shop's fleet before the Sentinel's before the Planner's).
- `POST /api/world/discharge`: `crew box rm` → seat freed. `POST /api/world/demolish`: `crew box rm` per member (only when the building is not empty; the escape hatch) → `crew fleet rm` → layout removal. It stops at the first failed step with per-step results. Then the demolition animation plays (the brief: discharge first, then the animation).
- Typed-name confirmations: the box name for discharge, the fleet or chair name for demolish. The dialog lists every box that will be deleted.
- Host buildings: demolishable with the typed chair name, in reverse build order. Each deletes the chair droid's box and its fleet, and the dialog says which duty stops.

**Files.** `cli/crew` (new `cmd_box` and `cmd_fleet`, with their table rows), `shared/lib/host/` (a box-deletion helper beside `claims.sh` and `pool.sh`, if the logic is shared), `fleet-floor/server/floor/{fleets.py,front.py,world.py}`, `fleet-floor/world/src/demolish.js`, `README.md` (the verbs), and `shared/docs/host-maintenance.md` (what deletion removes and keeps).

**Acceptance.**
- Discharging a member on the stub deletes its box (the stub `box` records the delete), its roster line, its pool assignment and its overrides. Its seat is free, and `crew status` no longer lists it. Its past sessions still count in Spend.
- Demolishing an empty crew building deletes its fleet directory, and `GET /api/fleets` no longer lists it.
- Demolishing a 3-member building deletes the three boxes, then the fleet.
- A failure at box #2 stops the sequence with an accurate report, and the building stays with its remaining member.
- `crew fleet rm` refuses a fleet whose roster still names a member. `crew box rm` refuses an off-roster box.
- The Planner HQ's demolish is refused while the Sentinel watch or the Mechanic shop stands, and the refusal names which.
- No deletion happens without the typed name (the route refuses a missing or wrong `confirm`).

**Tests.**
- `shared/test/cli-fleets.sh`: `fleet rm` refusals, deletion, the index no longer listing it, chair order.
- A new `shared/test/cli-box-rm.sh`: deletion through the stub `box`, the roster, pool and overrides removed, store history kept, refusals.
- `fleet-floor/test/world-demolish.py` and `world-builder.js`: the flows, including the typed confirmation.

**Changelog.** `### Added`: "`crew box rm` deletes a member's box and everything belonging to it (#N)"; "`crew fleet rm` deletes an empty fleet (#N)"; "Demolishing a building in the world discharges its members, then deletes its fleet (#N)".

### M9: Performance, visual QA and the drill

**Scope.** Doc 07's budgets, enforced, plus the real-host gate.

- Doc 07 rules: preloading and GPU warm-up behind the loader, no shader recompiles after warm-up, the fixed light pool, the locked view rendering one building, instancing for scatter, no per-poll material churn.
- The visual QA protocol (§4) as a script, its screenshot set attached to the PR, and the remaining flaws listed (never "done").
- Stress (§4.3) in CI at reduced duration, and in full locally.
- **Drill:** extend `drill/rehearsal-app.sh` (and `drill/rehearsal-app-surfaces.sh`) with a read-only world leg:
  - load `/world/` on the real host;
  - assert that `/api/world/state` and `crew status` **agree** on every box, using `drill/agreement.sh`'s classifier;
  - assert that every hired member has a droid at a seat with the right role;
  - assert, through the existing logging `box` wrapper, that **no mutating call** was made.
  - Optional `--allow-control`: train one member into a scratch fleet and demolish it (`drill/rehearsal-workspaces.sh` already makes scratch fleets).
  - Document the leg in `shared/docs/rehearsal.md` (CI diffs the documented leg set against the harness, #497).

**Files.** `fleet-floor/world/dev/{qa.js,stress.js}`, `fleet-floor/test/world-stress.js`, `drill/rehearsal-app.sh`, `drill/rehearsal-app-surfaces.sh`, `drill/rehearsal-page-read.js` (the world reader), and `shared/docs/rehearsal.md`.

**Acceptance.** The doc 07 budgets are met on the reference machine. The §4.3 thresholds are met. The drill leg is green on a real host, run by the operator, and recorded in `drills/<version>.md` for the release that ships it.

**Tests.** As listed. `parts.map` rows; the `world` part runs in ci-floor.

**Changelog.** `### Added`: the drill reads the world and checks it agrees with `crew status`.

### M10: Migration: the world becomes the floor

**Scope.** Q2 = B (decided 2026-12-05): Fleet World replaces the Call and the Cell as the floor's desktop page, within this project. The phone view stays as its own simple app (#932). Doc 09 §7.4 (routes and redirects) and §7.5 (the parity checklist) are the contract.

1. **Parity.** Every row of doc 09 §7.5 is ported to the world, with a walk against the stub, or dropped by a recorded product-owner decision. The parity table is committed as `fleet-floor/test/parity.md` and checked off row by row in the PR. Most of it lands earlier (M5 to M7); M10 closes the remainder:
   - roster editing in full (#764: add, remove, re-role, model, size, the etag);
   - registries, overrides and the review panel (#488, #879);
   - Vault (#765, #780, #864, including the engine App's manifest callback);
   - Pressure and Flow (#945 to #948);
   - every Cell tab (Live, Health, Size, Logins, Scope, Settings, Logs, Messages) with its keys;
   - Upgrade, Hire on a disarmed member (#912), Resize (#922);
   - Unhire without deletion, Logout, Force stop.
2. **Extract the phone app.** Today's phone layout (the same `index.html` under ~700 px; #930/#931) becomes `fleet-floor/phone/` (its own `build.sh`, `src/`, `index.html`), served at `/phone/`. Scope: fleets → members → member (bars, effects, quest log, Pause/Stop/Restart/Logs, Messages with the pinned composer), Start all and Stop all. It is dependency-free, with no canvas robot art. A member picture, if any, is the role's still. The phone walks (`browser.js`'s phone section and any phone-only checks) move with it.
3. **Switch the routes.** The front serves the world at `/`, `/phone/` for phones, and every redirect in doc 09 §7.4. The `#831` lobby page is replaced by the world's builder mode. `/world/` redirects to `/`.
4. **Move the source.** `fleet-floor/world/{src,index.html,build.sh,assets,vendor}` move up to `fleet-floor/`. The old `fleet-floor/src/app.js` (12,909 lines), `body.html`, `style.css` and the built `index.html` are removed. So are the 2D canvas art, the vendor robots, the rooms and the glitch grammar, and `fleet-floor/dev/whiteboard.*` with `seed.js` (the asset map of the retired art). `dev/prototypes/` stays as history only if the product owner wants it; otherwise it is removed with the art it prototyped.
5. **Tests.** Walks that drive the retired page are **ported** when their assertion still matters, or **removed** with a line in the PR saying why:
   - `browser.js`: control targeting, hostile text, the down box's reason, the log viewer;
   - `stale.js`, `churn.js`, `transition.js`, `stopped.js`, `hired.js`, `lobby.js`, `workspaces.js`, `motion.js`.
   The ported assertions run against the world: the box the operator looked at is the box acted on; hostile text stays text; a dead collector shows STALE; a removed or downed member under an open console returns to the building; an empty floor fills as members are hired. Update `test/run.sh`'s parts, `parts.map`, `cli.sh`'s greps of `index.html`, and the collector suites that grep `src/app.js` (`parts.map` header: "The collector suites grep src/app.js and index.html").
6. **Drill.** `drill/rehearsal-app.sh`, `rehearsal-app-surfaces.sh`, `rehearsal-page-read.js` and the `workspaces` leg (Messages to a real box, #931) read the world and the phone app instead of the Call. The read-only assertion (no mutating `box` call) is kept. `shared/docs/rehearsal.md` is updated, and CI's leg-set diff (#497) stays green.
7. **Docs.** Rewrite `fleet-floor/README.md` around the world:
   - remove "God-view floor", "Agent console", "The four vendors render as distinct units" and the DEMO-from-disk paragraph (there is no `file://` mode, Q12);
   - keep the collector, routes, auth, actions, jobs, roster and credentials sections;
   - add the world, the phone app, the routes table and the redirects.
   Update `shared/docs/roles.md` (Embodiment: role droids; the vendor-colour line removed, G20), the root `README.md` (the floor paragraph), and `examples/` comments that describe the Call.

**Files.**
- Moved: `fleet-floor/world/**` → `fleet-floor/`.
- Created: `fleet-floor/phone/**`, `fleet-floor/test/parity.md`, the ported walks.
- Removed: `fleet-floor/src/**` (old), the old `index.html`, `fleet-floor/dev/{whiteboard.*,seed.js,ASSETMAP.md,GIFS.md,gif.js}` (as applicable), `floor/lobby.html`, and retired walks.
- Touched: `fleet-floor/server/floor/{server.py,front.py}`, `fleet-floor/test/{run.sh,parts.map,cli.sh}`, `.github/workflows/ci-floor.yml` (the freshness checks for the world and the phone pages), `drill/*` as above, `fleet-floor/README.md`, `shared/docs/{roles.md,rehearsal.md}`, `README.md`.

**Acceptance.**
- Every row of the parity checklist is ported or dropped by decision.
- Every old address in doc 09 §7.4 lands on its new home (a walk visits each).
- `/` on a desktop is the world, and on a phone is `/phone/`. `/f/<id>/api/…` is unchanged (the drill's floor-versus-CLI agreement still passes).
- No code, asset or test of the 2D desktop views remains. `grep -r drawFloor\|buildTiles fleet-floor/` finds nothing.
- ci-floor, ci-shell and scope-coverage are green.
- The drill's app leg is green on a real host, run by the operator.

**Changelog.** `### Changed`: "BREAKING: the floor's desktop page is Fleet World; the Call and the Cell are retired, and their addresses redirect (#N)"; "The phone view is its own page at `/phone/` (#N)". `### Removed`: "The floor's 2D desktop views and their vendor robots (#N)".

### M11: Documentation and clean-up

**Scope.**
- `fleet-floor/README.md` final pass (after M10's rewrite): URL, modes (LIVE, the in-app demo host), what the world reads, every route added, tests, assets and their provenance, the visual QA protocol.
- Remove `fleet-world/reference/` (13 MB), keeping `fleet-world/spec/`, or move the spec under `fleet-floor/docs/world/`. Either way, update the labeler row.
- The **#932 record**: a human updates #932's body with the superseded rulings (doc 09 §0.2) and the decisions of 2026-12-05 (doc 09 §11), and closes it with the epic. Agents MUST NOT comment on #932 on the product owner's behalf.

**Acceptance.** The docs check in `cli.sh` is green, every test is named in a README, and the reference folder is gone or its retention is a recorded decision.

---

## 4. Visual QA protocol

Every PR that changes what the world looks like (M2 to M9) MUST run this protocol and attach its output. It encodes the product owner's standing instruction: inspect close-ups from many angles each loop, list the remaining flaws, and never declare a look done because the requested change landed.

### 4.1 Rendering environment

- **Headless Chrome with swiftshader**, driven by `playwright-core` (already the floor's driver; `PW_CHROME` points at the browser, as ci-floor resolves it, `.github/workflows/ci-floor.yml:113-117`).
- Flags: `--use-angle=swiftshader --enable-unsafe-swiftshader --no-sandbox --enable-webgl --ignore-gpu-blocklist`. Locally a Playwright-cached `chrome-headless-shell` works. In a minimal box, missing system libraries are unpacked into a scratch directory and put on `LD_LIBRARY_PATH`.
- Serve with `crew floor` against the stub (LIVE screenshots) **and** with a static server (DEMO). Never review from Blender renders: the browser (ACES plus bloom) is the true look.
- **Determinism.** The page exposes test hooks, active only under `?qa=1`:
  - a fixed clock (`window.__FCLK`, as the prototype's lock view already reads it);
  - a seeded PRNG installed before module load (the floor's `dev/seed.js` precedent);
  - a fixed device pixel ratio of 1;
  - `window.__qa = {ready, camera(preset), select(box), open(building), frames(n)}`.
- Each shot waits for `__qa.ready` (assets loaded, programs compiled, N frames rendered), so no shot races the loader.

### 4.2 The shot list (multi-angle, critical review)

For each changed subject, at **1920×1080 landscape** (the world is a landscape app) and at 1366×768:

| Subject | Required shots |
|---|---|
| World | home view; four compass views at 35° elevation; top-down; the minimap close-up; dusk and day if lighting changed |
| Each building type | closed exterior at front, ¾, profile, back, top and below-eave; each status (closed, open, operating) at the home zoom; the locked view (roof lifted) framed; construction at 0, 50 and 100%; demolition at 30 and 70% |
| Each droid role | front, ¾, profile, back, top and below; each behaviour (working at the 0.90 m bench, idle, asleep in its pod, held, silent, training); a close-up of the face and hands at the bench (penetration check); the label and floor ring in each of the 10 slot colours |
| Crew room | full cutaway with 10 seats occupied in mixed states; the triage at the desk; an overflow strip for a roster longer than 10 |
| HUD | the console at each selection level; every window open once; Needs you with critical items; the `?` overlay; disabled buttons with tooltips |
| Portrait | each role in the video-call frame, working and silent |

Each shot is taken **with bloom on and off** where emissives matter.

**Review.** The reviewer of the screenshots, and the builder before requesting review, MUST:
- look at every shot at 100% crop on the subject that changed;
- check the exact feature the change targeted, at close range;
- check the side-effects (what moved, what is now exposed);
- check value contrast of droids against floors and ground (doc 01, principle 2);
- write a **"Remaining flaws"** list in the PR body.

An empty list MUST be justified shot by shot. "Looks good" is not a review.

Rig checks for any new or changed clip: bend every joint to its limits, from several angles, with backfaces shown magenta, and confirm no inverted normals or mesh tears in any frame of the clip.

### 4.3 Stress test

The prototype's harness (`reference/fleet/mktest.py`: `?stress=1`, `?sub=N&dt=s`, `?allsleep=1`) is the model, rebuilt as `fleet-floor/world/dev/stress.js` and `fleet-floor/test/world-stress.js`:

- **Load:** every crew building filled to 10 (mixed roles, at most one triage each), all three chairs present, 8 crew buildings (80 droids plus 3 chairs). Every 15 simulated seconds, reshuffle states (40% working, 35% idle, 25% asleep, with occasional silent).
- **Accelerated simulation:** `sub` steps per frame at a fixed `dt` (0.05 s), for 10 simulated minutes in full (2 in CI).
- **Measures and thresholds:**

| Metric | Definition | Threshold |
|---|---|---|
| Worst gap ratio | min over same-room droid pairs of distance / (sum of collision radii) | ≥ 1.0 (no overlap); builder radius covers its legs (1.25 m) |
| Bay intrusions | steps a droid spends inside a cubicle that is not its own, or in the triage office | 0 |
| Stuck windows | 3 s windows in which a walking droid moves < 0.4 m | 0 per 10 min (CI: 0 per 2 min) |
| Teleports | frame-to-frame displacement > 1 m outside first load | 0 |
| Shader programs | `renderer.info.programs.length` after warm-up, across opening every building and every state | unchanged |
| Frame time | p95 and max CPU frame time in the update loop (not GPU, which swiftshader distorts) | within doc 07's budget |
| Memory | `performance.memory.usedJSHeapSize` after 10 min against after 1 min | growth < 10% |
| Poll apply | time to apply a `/api/world/state` diff with 83 units | < 4 ms p95 |

- **Variants:** `allsleep` (everyone walks to their pod at once, the pod-congestion case); `poll-storm` (state changes arriving every poll for every droid); `open-all` (open and close each building in turn for 2 min).
- Results are printed as one JSON line and, in CI, asserted. The full run's JSON and its worst-moment screenshots are attached to M4 and M9 PRs.

---

## 5. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| **Role versus vendor drift.** Someone ports the prototype's `VC` vendor palette, or "unifies" the world with the Call's vendor units. | Violates the product owner's requirement. | M4's permutation test (identical scene for any `agent`). The README states the difference. Review checklist. |
| **Multi-role lines and missing roles.** | Wrong droid, or none. | One role per member, refused for new lines (Q3). Legacy lines reported (`crew status`, `role_error`) and drawn as warning placeholders. No heuristic. Fixtures. |
| **#932's one-repository rule meets existing workspaces.** | Existing fleets look broken (closed). | Enforced (decided, Q1). Report existing fleets, do not break them. Migration is the operator's choice. |
| **Child floors per fleet.** The aggregate starts N Python processes. | Host memory. | Measure in M1. Document it. A future in-process aggregate MAY replace the children's polls. |
| **One job at a time.** Training queues behind any running job, including the scheduled maintenance lock. | Slow training at busy times. | Visible queue with its reason. The phases show "waiting for the host's job slot: <job>". |
| **Training needs a human login.** | A trained droid cannot work yet. | Training ends at hired (Q5); LOGIN NEEDED is a visible held state with a Vault shortcut; pool assignment offered in the dialog. |
| **Destructive demolish and discharge.** | Lost fleets, boxes and member data, irreversibly (`crew box rm` deletes the box and everything belonging to it). | The decided behaviour (Q6, Q8). Typed names. The dialog lists every box to be deleted. Refusals for off-roster boxes, held actions and host buildings out of reverse order. Per-step stop. Store history kept. Tested against the stub `box` only; the drill's optional control leg uses scratch fleets. |
| **CSRF on Basic auth (existing).** | A cross-site post could act. | New routes hardened (M6). The floor-wide fix goes through its own issue (M0). |
| **Headless WebGL flakiness in CI** (swiftshader speed, driver availability). | Red or skipped page tests. | Deterministic hooks, CPU-time metrics, reduced CI durations, and `FLOOR_TEST_REQUIRE_BROWSER=1` so a missing browser fails rather than skips. |
| **Asset weight** (~5 MB in the tree and the installer payload; 13 MB of reference). | Repo and installer growth. | `.glb` conversion, the meshopt and WebP already used, measured before and after in M2; remove `reference/` in M10; Q11. |
| **three.js r146 is old.** | Security and maintenance. | Vendored with checksums. No network. Upgrades in their own PR with the full QA protocol. |
| **Stale data looks calm.** | An operator trusts a frozen world. | The STALE rule (doc 09 §3.3), and a `stale.js`-style test that kills the collector under the world. |
| **Scope coverage.** `fleet-world/` is unmapped. | A red check on the spec PR. | M0 adds the row. |
| **Retiring the Call and Cell (M10).** It is a BREAKING change to the floor's main page. | Lost features, broken bookmarks, drill regressions, operators without a fallback. | The parity checklist (doc 09 §7.5) gates the switch. Redirects for every old address, each walked. The phone app stays. The drill moves in the same milestone. The preview runs beside the Call from M2 to M9, so operators try it first. |
| **No WebGL means no desktop floor** after M10. | An operator on a machine without WebGL sees only the phone app. | The notice links to `/phone/`, which covers the daily actions. The CLI remains complete. |
| **The in-app demo inside LIVE.** | A demo action reaching crew, or the demo overwriting the host's world. | The sandbox refuses non-GET requests and never PUTs the layout (doc 09 §9), asserted in M2. |
| **Changes in `cli/crew` or `shared/lib` during a release window.** | Drill re-runs. | Batch engine changes (M1 one-repo rule, M7 chair-init, M8 `fleet rm`) and follow `drills/README.md`'s window rules. |

---

## 6. Decisions

Every question in doc 09 §11 was **decided by the product owner on 2026-12-05**. This table maps each decision to the milestones it shapes. Nothing in this plan waits on an answer.

| Decision | Shapes |
|---|---|
| Q1: one repository per fleet, enforced | M1 (the rule), M3 (the "needs one repository" plate), M7 (New room) |
| Q2: B, Fleet World is the new floor; the Call and Cell retire; the phone app stays | M2 (preview at `/world/`), M5 to M7 (parity work), **M10** (the migration) |
| Q3: B, one role per member; multi-role lines refused, legacy ones reported and drawn with a warning | M1 (refusal, `role_error`), M4 (the placeholder) |
| Q4: fixed 10 seats, no capacity field | M1, M4, M7 |
| Q5: A, training ends at hired; then LOGIN NEEDED | M7 (phases) |
| Q6: demolish deletes the fleet; discharge deletes boxes through `crew box rm` | **M8** |
| Q7: B, a real reject verb (`/api/queue/reject`, `crew queue reject`) | M5 (Dismiss on all three), M6 (the verb) |
| Q8: A, host buildings demolishable, typed name, reverse build order | M8 |
| Q9: Stop all and Down include the chairs | M6 |
| Q10: covered by Q2; the vendor-robot conflict is resolved by retirement | M10 |
| Q11: A, assets ship in the installer payload | M2 (measured payload size) |
| Q12: no standalone demo build; the in-app demo host stays, sandboxed in LIVE | M2 (no `--standalone`, no `file://`; the sandbox refuses writes), M3 (Load demo host) |
| Q13: A, every operator login edits the layout, journalled | M1 (journal), M3 |
| Q14: A, a fleet on another host is not drawn; multi-host is a separate epic | out of scope |
| Q15: A, enqueue confirms; a stale or failed plan at the head stops the queue and asks | M7 (queue), M5 (the Needs you `world` source) |

Still out of scope: the biome picker UI (only the bootstrap flag is planned), multi-host, and the foreman (0.1.5).

---


## 7. Definition of done

Fleet World is done when all of the following hold:

1. **It is the floor.** `crew floor` serves the world at `/` on the desktop and the phone app at `/phone/`, behind the floor's auth. Every old Call and Cell address redirects (doc 09 §7.4). The 2D desktop views, their vendor robots and their tests are gone (M10). The page makes no request outside the floor's origin, and every new mutating route refuses cross-site posts.
2. **At parity.** Every row of doc 09 §7.5 is ported, or dropped by a recorded product-owner decision. An operator can do in the world everything they could do in the Call and the Cell.
3. **True in LIVE.** Every building, droid, status, panel and number comes from a collector endpoint listed in doc 09. Nothing is simulated in LIVE. A dead collector turns the world STALE within two polls. The in-app demo host cannot write to crew or to the host's world.
4. **Role-based.** Droids are chosen by role alone, proven by M4's permutation test. The vendor appears only as card text. Every project-fleet member has exactly one role, and legacy multi-role lines are reported and drawn as warnings.
5. **#932 honoured or explicitly superseded.** Every ruling in doc 09 §0.1 is implemented, and every supersession in §0.2 is documented in the README and the PR bodies:
   - one fleet, one repository;
   - seats fixed at 10 (superseding #932's 1 to 10);
   - training with a queue, costs and refunds;
   - the state-is-place rule;
   - the bottom console;
   - the selection levels;
   - no group messaging;
   - help;
   - the phone as its own app;
   - role droids;
   - no Call or Cell page.
6. **The builder works end to end.**
   - Place Planner HQ → train the planner → Sentinel watch → Mechanic shop → found a room for one repository → train triage, builder and reviewer (each done at hired, then LOGIN NEEDED until logged in) → the building goes closed → open → operating.
   - Demolish an empty room → its fleet is deleted. Demolish a staffed room → its members are discharged (boxes and everything belonging to them deleted), then the fleet.
   - Demolish the host buildings in reverse build order.
   - All of it in LIVE against the stub, and the read-only half on a real host in the drill.
7. **Operations work.**
   - Needs you: approve, and dismiss through the new reject verb for planner and mechanic items.
   - Scheduler, Policy, Spend, Pressure, Jobs, Planner, Sentinel, Mechanic and Vault.
   - Start all, Stop all, Up and Down, the chairs included.
   - Member and room actions, with claims and confirm tiers.
8. **Fast and smooth.** Doc 07's budgets and §4.3's thresholds are met. No shader compiles after warm-up. No teleports.
9. **Reviewed visually.** The §4 shot set is attached to the final M9 PR, with its "Remaining flaws" list either empty with justification or accepted by the product owner.
10. **Tested.** New parts and walks are green in ci-floor, engine suites are green in ci-shell (including `crew box rm`, `crew fleet rm`, `crew queue reject` and the one-role and one-repository rules), every test is named in a README, and `parts.map` covers every path.
11. **Documented and released properly.**
    - Every behaviour change has a `changelog.d/<issue>.md` fragment, with M10's marked BREAKING.
    - `fleet-floor/README.md`, `shared/docs/roles.md`, `shared/docs/rehearsal.md` and the root `README.md` describe the world, not the Call.
    - The drill leg is recorded for the release that ships it.
    - Assets ship in the installer payload.
    - `fleet-world/reference/` is removed, or its retention is a recorded decision.
12. **The board is honest.** The epic's issues are closed by their PRs. A human has updated #932 with what was superseded and decided, and closed it.
