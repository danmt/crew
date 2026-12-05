# 10: Implementation plan

An end-to-end plan for building Fleet World inside crew, as ordered milestones. Each milestone gives its scope, the files to create or touch, acceptance criteria, and the tests and drills to add. The plan follows crew's conventions: `AGENTS.md` → `.ceremony/AGENTS.md`, `CONTRIBUTING.md`, the review panel, `scope:*` labels, `changelog.d/` fragments and the drill.

**Parent issue: heavy-duty/crew#932** (concept, `blocked`). Its dependency #930 closed with PR #931. Doc 09 §0 maps #932's rulings to this spec, lists what the prototype has since superseded, and gives the disposition of #932's "Blocked on" and "Open" items. This plan turns those into milestones (M0, M1, M4, M10) and open questions (§6).

Keywords: **MUST**, **SHOULD** and **MAY** follow RFC 2119. Doc numbers refer to this spec folder: 01 overview, 02 world and biome, 03 buildings, 04 droids and assets, 05 behaviour and portrait, 06 data model and persistence, 07 performance, 08 HUD, 09 crew integration.

---

## 1. Principles

1. **Rebuild cleanly from the spec. Do not port the patch chain.** `fleet-world/reference/fleet/` is a single-file prototype that grew through 30 `patch*.py` string surgeries over `orig.html` (`reference/fleet/build.sh` replays them). It is evidence of what the product owner approved, not a codebase.
   - The implementation MUST NOT run, vendor or translate those patches.
   - It MUST NOT copy the built `index.html` script wholesale.
   - It MAY lift small, self-contained pieces (a shader snippet, the footprint polygons in `HL`, the seat layout in `LAYOUT`, the building animation functions in `reference/fleet/bldanim.js`) when the PR names their origin and they are rewritten to the spec's names (planner, not `lead`; `fleet`, not `zone`; `role`, not vendor).
   - When the spec and the prototype disagree, the spec wins. When the spec is silent, the prototype's behaviour is the reference, and the PR MUST say so.
2. **The role picks the droid.** Fleet World is role-based. The existing floor's Call and Cell draw vendor units (`fleet-floor/README.md`, "The four vendors render as distinct units"), and `shared/docs/roles.md:19,22` describe vendor colours. This difference is deliberate. M4 tests it, M10 documents it, and no milestone changes the Call or the Cell's art.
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
| Scope labels | `scope:fleet-floor` for everything under `fleet-floor/**` (labeler, `.github/labeler.yml:43-45`). Add `scope:cli` for `cli/crew` (M1, M7, M8), `scope:duty` for `shared/lib` (M1 one-repo rule, M8), `scope:drill` for `drill/` (M9), `scope:docs` for `shared/docs/` and READMEs (M10), and `scope:ci` for workflow changes. | `.github/labels.conf:5-17` |
| Scope coverage | Every new directory MUST match a labeler row in the **same** PR that adds it. `fleet-floor/world/**` is already covered by `fleet-floor/**`. The spec folder `fleet-world/` is **not** covered: the PR that lands this spec MUST add a row (suggested: `fleet-world/**` under `scope:docs`) or an entry in `.github/scope-coverage.allow` with its reason. | CONTRIBUTING §4, `scope-coverage.yml` |
| Changelog | Every behaviour change writes `changelog.d/<issue>.md`, with entries under `### Added`, `### Changed`, `### Fixed` or `### Removed`. One line per user-visible change. Lead with the surface. Cite `(#N)`. Respect the per-entry cap in `.ceremony/BUILDER.md`. Never edit `CHANGELOG.md`. | CONTRIBUTING "Changelog entries" |
| Version | Never hand-edit `VERSION` (`0.1.4-rc32-dev` today). The release ceremony stamps and re-arms it. A milestone that touches `cli/crew` or `shared/lib` changes the engine and is subject to the release window's drill rules (`drills/README.md`, "Adapting the drill to the window"). Milestones confined to `fleet-floor/` and docs fold into the next candidate, as #931 did. | CONTRIBUTING "Releasing", #931 "Restart rule" |
| Checks | `ci-floor.yml` (floor parts plus the built-page freshness check), `ci-shell.yml` (engine suites, for `cli/` and `shared/`), `release-guards.yml`, `scope-coverage.yml`. CI does not run on drafts. Marking a PR ready runs them. | CONTRIBUTING §4 |
| Test parts | New floor tests register in `fleet-floor/test/run.sh`'s parts and in `fleet-floor/test/parts.map`. A new walk MUST be named in `fleet-floor/README.md` (`cli.sh`'s docs check greps for `test/<name>.js`). Browser tests skip loudly locally and MUST fail in CI when the browser is missing (`FLOOR_TEST_REQUIRE_BROWSER=1`). | `fleet-floor/README.md`, "Tests"; `parts.map` header |
| Evidence | A UI PR attaches screenshots from the visual QA protocol (§4) on an evidence branch, as #931 did. | #931 |
| No infrastructure from agents | Builders MUST NOT run `box setup-host`, `box teardown-host` or the drill from inside a box. The drill is the operator's real-host gate before a release handoff. | user rules; CONTRIBUTING "Releasing" |

---

## 3. Milestones

The order is a dependency order. M2 and M3 MAY overlap with M1 once M1's endpoint shapes are merged, and M5 and M6 MAY interleave. **Each milestone ends green and shippable**: the world page is reachable from M2 on, in DEMO mode at least, and LIVE features light up as their endpoints land.

### M0: Governance and unblocking

**Scope.** Convert this spec into the board's state, and clear #932's blockers.

- Open a **Discussion** "Fleet World: implementation plan (spec on `fleet-world-spec`)" that links #932 and this folder. Triage converges it into:
  - an **epic** (child of #932) with M1 to M10 as issues;
  - **"One fleet, one repository"**: #932's first blocker, which "needs its own issue" (doc 09 G21; decided: enforced);
  - **"floor: mutating routes accept cross-site form posts"**: the CSRF finding (doc 09 §8.2, G19), as its own issue, never folded silently into a world PR;
  - **"roles.md: droids are role-based on the world"** (G20), which MAY fold into M10.
- The `blocked` label on #932 is a human's to lift (CONTRIBUTING, "Labels — who sets what"). It SHOULD come off once the epic exists, since #930 and #931 have landed and the models exist.
- The product owner answers the doc 09 §11 questions, or accepts their defaults, in the Discussion **before M1 merges**. Q1, Q4, Q6 and Q9 are already decided (doc 09 §11). Q2, Q5 and Q15 change data shapes.
- The PR that lands this spec folder (docs only) adds the scope row for `fleet-world/**`.

**Files.** `.github/labeler.yml` (or `.github/scope-coverage.allow`) and `fleet-world/spec/*` only.

**Acceptance.** The epic and its issues exist with scope labels. The CSRF issue exists. The open questions carry answers or recorded defaults. `scope-coverage` is green on the spec PR.

**Tests.** None, beyond `scope-coverage` and `release-guards` on the docs PR.

### M1: Collector data contract (read side) and the layout store

**Scope.** Everything the page reads, before any page exists: doc 09 G1, G2, G3, G18, G21 (enforcement), G22, G24 (optional now).

- Unit record: add `roles[]`, `role` and `fleet` (doc 09 §4.7). The droid-role decision lives in `units.py` beside `health_status()` (`units.py:867`) as `droid_role(roles, fleet_kind)`, and `unit_defaults()` (`units.py:674`) gains the keys.
- `GET /api/world/state` (doc 09 §4.1): a new module `floor/world.py`, routed in `server.py:policy_route` style as host-level, built from the front's `self.fleet.get()` plus the children over `front.proxy` credentials, concurrently, with a per-child timeout and `stale` marking. It adds `host.name` and `repos[]` (seats are fixed at 10, so there is no `seats` field).
- `GET/PUT /api/world` plus `<data dir>/world/world.json`, etag, atomic write, `.world-journal.log` (doc 09 §4.2, §6). Validation is doc 06's schema, implemented server-side in Python (the page re-validates).
- **One fleet, one repository** (the #932 blocker), as its triage issue rules. The expected shape: `registry-set kind=work` on a project fleet refuses a second entry, `crew init --fleet <id> --repo <owner/repo>` writes it, and `crew status` names a project fleet with zero or several work entries. Chair fleets are exempt.
- Biome plumbing (doc 09 §6.2): `WORLD_BIOME` read from `service.conf`, default `dust`, copied into a new `world.json`. `crew service setup --biome` MAY wait for the biome feature, but the read path and the PUT refusal of a changed biome land here.
- Measure child-floor cost: RSS and threads per child with 4 and 10 fleets on the stub. Record the numbers in the PR body and the README.

**Files.** Touch `fleet-floor/server/floor/{units.py,server.py,front.py,roster.py,registry.py,__init__.py}` and `fleet-floor/README.md` (the route table). Create `fleet-floor/server/floor/world.py`. For the one-repo rule, touch `cli/crew` (`init_fleet`, around line 7706) and `fleet-floor/server/floor/registry.py`.

**Acceptance.**
- Every unit in `/api/fleet` and `/api/world/state` carries `roles`, `role` and `fleet`.
  - A multi-role line yields the first droid role.
  - A line whose roles hold no droid role yields `role: null`.
  - **No code path reads `agent` to decide `role`.**
- `/api/world/state` answers within 1 s on the stub with 6 fleets, one of them a dead child (marked `stale`, with its last snapshot).
- `PUT /api/world` with a stale etag answers `409` and writes nothing. An invalid document answers `400` and writes nothing. A changed `biome` answers `400`. Every write is journalled with the actor.
- `world.json` is created on first GET with a random seed and the bootstrap biome, mode `0640`.
- A second work repository on a project fleet is refused by name. The existing multi-repo fleet fixture is reported, not broken.

**Tests.**
- `fleet-floor/test/world-state.py` (collector part): the aggregate, stale children and role derivation over a fixture with every role, a multi-role line and an unknown role.
- `fleet-floor/test/floor/world.sh` (collector, cli): the layout store's etag and validation, the journal and the file mode.
- Extend `test/fixtures/` with a multi-fleet host (planner, sentinel, mechanic and three project fleets) reused by every later milestone.
- Engine side: `shared/test/cli-fleets.sh` cases for the one-repo rule.
- `parts.map` rows for the new files.

**Changelog.** `### Added`: "The floor serves the whole host's fleets in one snapshot, each member with its role (#N)", and "The host keeps one world layout, shared by every operator (#N)". `### Changed`: the one-repository rule, as triage words it.

### M2: The page shell, delivery and DEMO

**Scope.** `/world/` exists, loads, and shows the planet with demo buildings. No droids yet.

- Create `fleet-floor/world/` (doc 09 §7.2): `build.sh`, `src/`, `index.html` (built, committed), `vendor/three/` (r146 exactly as the prototype: `three.min.js`, `GLTFLoader.js`, `SkeletonUtils.js`, `meshopt_decoder.js`, plus `LICENSE`, `VERSION` and `SHA256SUMS`), `assets/` (role-named, `manifest.json` with sha256s), `README.md`, and `.gitignore` (`world-standalone.html`).
- Convert the reference assets: the `*.json` glTF with `bin64` (`reference/fleet/m/`) becomes `.glb`, renamed by role (`c7_*` → reviewer, `grok_*` → triage, `codex_*` → builder, `leader_*` → planner; see doc 04's table). This is lossless: the conversion script lives in `fleet-floor/world/dev/` and is run once. Its output is committed.
- Collector routes: `GET /world/` and `GET /world/assets/<name>` (allowlisted from the manifest, immutable cache, `nosniff`, CSP, behind auth), and a `/f/<id>/world/` redirect (doc 09 §7.4).
- The mode switch (doc 09 §9): `file://` or no `/api/world/state` → DEMO; `401` → unauthorized; live → LIVE (empty or not). `src/demo.js` holds the demo dataset in crew's field names, with members carrying `role` and `agent`.
- Loader, planet and biome (doc 02); the start screen (Load demo world / Build your own); home camera; the WebGL-unavailable notice; the phone hand-off to the Call's phone view (#932: the phone is its own simple app); a **World** link in the lobby and the Call's command card (`W`).
- `build.sh --standalone` for the double-click demo.

**Files.** Create `fleet-floor/world/**`. Touch `fleet-floor/server/floor/server.py` (routes), `fleet-floor/server/floor/lobby.html`, `fleet-floor/src/{app.js,body.html}` (the World link only), `fleet-floor/build.sh` (no change to the floor page's build beyond the link), `.github/workflows/ci-floor.yml` (world freshness check: run `fleet-floor/world/build.sh` and `git diff --exit-code fleet-floor/world/index.html fleet-floor/world/assets/manifest.json`), and `fleet-floor/test/parts.map`.

**Acceptance.**
- `crew floor` serves `/world/` behind auth. The page loads with **zero** requests to any origin other than the floor (asserted).
- Every asset hash matches the manifest. A tampered asset fails the build.
- DEMO via a static server and via `--standalone` from disk both reach the start screen.
- LIVE with no fleets shows the builder with only Planner HQ available.
- No string `cdn.` or `https://` in the built page's script sources (asserted).
- With WebGL disabled, the notice and a Call link appear within 2 s.

**Tests.**
- `fleet-floor/test/world-page.js` (a new part, `world`, that needs WebGL): DEMO and LIVE boots, request interception (fail on any external request), 401 handling, the phone redirect, and the WebGL-off notice.
- `test/cli.sh`: the `/world/` route is behind auth, and an asset outside the manifest returns `404`.
- ci-floor's browser step adds the swiftshader flags (§4.1).

**Changelog.** `### Added`: "Fleet World at `/world/`: the host's fleets as a settlement on a small planet, in DEMO until its data lands (#N)".

### M3: Buildings and the world builder (layout only)

**Scope.** Doc 03 and doc 06 against the server layout store.

- Building kits: crew building v6, Planner HQ, Sentinel watch and Mechanic shop. Each has a closed exterior with personality and wear, and a cutaway interior. Footprints come from `HL` and `layout6.py` (reference).
- Placement ghost, minimum 1 m gap, rotation, the unlock order (Planner HQ → Sentinel watch → Mechanic shop → crew buildings), and the construction and demolition animations (presentational, with progress bars), from doc 03.
- **Locked building view** (supersedes #932's room selection; doc 09 §0.2): click → roof lift → frame → render alone. Esc, home or empty terrain closes it. One open at a time. Hover highlight and tooltips. The minimap shows footprints in role colours.
- Building status **closed / open / operating** from `/api/world/state` (doc 09 §3.3), and the closed "needs one repository" plate (G21).
- Unplaced fleets ("Not on the map" plus Place), orphan buildings (abandoned, Clear lot), Arrange automatically (LIVE), Load demo world (DEMO).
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
- Needs you: Approve and Dismiss as crew allows today (doc 09 §3.5). `POST /api/queue/reject` only if Q7 is answered yes.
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
- A trained droid stands at its seat as **held / LOGIN NEEDED** until `authfail` clears (Q5 default).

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

**Scope.** Doc 09 G6: discharge a member; demolish a crew building or a host building.

- CLI: `crew fleet rm <id>`. It refuses while any member is hired or the fleet holds an action. It **deletes** `fleets/<id>/` (decided, Q6), stops the child floor, and journals the removal. It is added to the `CMDS` table (`cli/crew:734-776`) with its help row.
- `POST /api/world/demolish`: unhire each member (`logout` per the dialog) → roster-set empty → `crew fleet rm` → layout removal. It stops at the first failed step with per-step results. Then the demolition animation plays (the brief: discharge first, then the animation).
- Discharge a single member: unhire + roster-set without its line + free its seat.
- Host building demolish behind a typed name (Q8).

**Files.** `cli/crew` (new `cmd_fleet` or an `init`-sibling verb), `fleet-floor/server/floor/{fleets.py,front.py,world.py}`, `fleet-floor/world/src/demolish.js`, `README.md` (the verb), and `shared/docs/` if host maintenance is affected.

**Acceptance.**
- Demolishing a 3-member fleet on the stub unhires all three, empties the roster, and deletes the fleet directory. `GET /api/fleets` no longer lists it. Its three boxes are deleted (discharge, decided) and no longer appear in `crew status`.
- A failure at unhire #2 stops the sequence with an accurate report, and the building stays.
- `crew fleet rm` refuses a fleet with a hired member.
- Nothing is deleted on disk.

**Tests.**
- `shared/test/cli-fleets.sh` (`fleet rm` refusals, deletion, the index no longer listing it).
- `fleet-floor/test/world-demolish.py`.
- `world-builder.js` (the demolish flow, including the typed confirmation).

**Changelog.** `### Added`: `crew fleet rm` deletes an empty fleet; demolishing a building discharges its members first.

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

### M10: Documentation, clean-up and the next decision

**Scope.**
- `fleet-floor/README.md`: a **Fleet World** section covering the URL, modes, what it reads, the routes added, tests and assets. It MUST state that **the world draws role droids while the Call and Cell draw vendor units**, deliberately.
- `fleet-floor/world/README.md`: build, vendoring, asset licences and provenance, the standalone demo, and the QA protocol.
- `shared/docs/roles.md`: the Embodiment column gains the world's role droids (G20). "in their vendor's colour" applies to the Call only.
- Remove `fleet-world/reference/` (13 MB), keeping `fleet-world/spec/`, or move the spec under `fleet-floor/world/docs/`. Either way, update the labeler row.
- The **#932 decision record**: a Discussion asking whether the world replaces the Call and Cell on the desktop (#932's "no Call page and no Cell page"; Q2), and whether the floor keeps its 2D room art (#932 open item; Q10), with M9's evidence. A human updates #932's body with the superseded rulings (doc 09 §0.2). Agents MUST NOT comment on #932 on the product owner's behalf.

**Acceptance.** The docs check in `cli.sh` is green, every new test is named in a README, and the reference folder is gone or its removal is a recorded decision.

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
| **Multi-role lines and missing roles.** | Wrong droid, or none. | Collector-decided `role`; Q3; fixtures. |
| **#932's one-repository rule meets existing workspaces.** | Existing fleets look broken (closed). | Enforced (decided, Q1). Report existing fleets, do not break them. Migration is the operator's choice. |
| **Child floors per fleet.** The aggregate starts N Python processes. | Host memory. | Measure in M1. Document it. A future in-process aggregate MAY replace the children's polls. |
| **One job at a time.** Training queues behind any running job, including the scheduled maintenance lock. | Slow training at busy times. | Visible queue with its reason. The phases show "waiting for the host's job slot: <job>". |
| **Training needs a human login.** | A "trained" droid cannot work. | Q5: held / LOGIN NEEDED; pool assignment offered in the dialog. |
| **Destructive demolish.** | Lost fleet definition. | Deletion is the decided behaviour (Q6): rebuild by placing the building again. Typed confirmation. Unhire first. Per-step stop. |
| **CSRF on Basic auth (existing).** | A cross-site post could act. | New routes hardened (M6). The floor-wide fix goes through its own issue (M0). |
| **Headless WebGL flakiness in CI** (swiftshader speed, driver availability). | Red or skipped page tests. | Deterministic hooks, CPU-time metrics, reduced CI durations, and `FLOOR_TEST_REQUIRE_BROWSER=1` so a missing browser fails rather than skips. |
| **Asset weight** (~5 MB in the tree and the installer payload; 13 MB of reference). | Repo and installer growth. | `.glb` conversion, the meshopt and WebP already used, measured before and after in M2; remove `reference/` in M10; Q11. |
| **three.js r146 is old.** | Security and maintenance. | Vendored with checksums. No network. Upgrades in their own PR with the full QA protocol. |
| **Stale data looks calm.** | An operator trusts a frozen world. | The STALE rule (doc 09 §3.3), and a `stale.js`-style test that kills the collector under the world. |
| **Scope coverage.** `fleet-world/` is unmapped. | A red check on the spec PR. | M0 adds the row. |
| **Changes in `cli/crew` or `shared/lib` during a release window.** | Drill re-runs. | Batch engine changes (M1 one-repo rule, M7 chair-init, M8 `fleet rm`) and follow `drills/README.md`'s window rules. |

---

## 6. Open questions

Doc 09 §11 holds the full list (Q1 to Q15) with defaults. These block milestones:

| Blocks | Question |
|---|---|
| M1 | Q3 (multi-role display). Q1 and Q4 are decided: one repository per fleet, fixed 10 seats. |
| M6 | Q7 (reject verb for proposals and remedies). Q9 is decided: Stop all and Down include the chairs. |
| M7 | Q5 (login as part of training); Q15 (does the enqueue confirm?) |
| M8 | Q8 (demolishing host buildings). Q6 is decided: delete the fleet. |
| M10 | Q2 and Q10 (#932: replace the Call/Cell? keep the 2D art?); Q11 and Q12 (asset shipping; the standalone demo as a release artifact) |
| Out of scope | Q14 (#932 open item: a fleet on another host); the biome picker UI (only the bootstrap flag is planned); the foreman (0.1.5) |

---

## 7. Definition of done

Fleet World is done when all of the following hold:

1. **Reachable and safe.** `crew floor` serves `/world/` behind the floor's auth, from every fleet's page and the lobby. It makes no request outside the floor's origin, and every new mutating route refuses cross-site posts.
2. **True in LIVE.** Every building, droid, status, panel and number comes from a collector endpoint listed in doc 09. Nothing is simulated in LIVE. A dead collector turns the world STALE within two polls.
3. **Role-based.** Droids are chosen by role alone, proven by M4's permutation test. The vendor appears only as card text.
4. **#932 honoured or explicitly superseded.** Every ruling in doc 09 §0.1 is implemented, and every supersession in §0.2 is documented in the README and the PR bodies:
   - one fleet, one repository;
   - seats fixed at 10 (superseding #932's 1 to 10);
   - training with a queue, costs and refunds;
   - the state-is-place rule;
   - the bottom console;
   - the selection levels;
   - no group messaging;
   - help;
   - the phone app via the floor;
   - role droids.
5. **The builder works end to end.**
   - Place Planner HQ → train the planner → Sentinel watch → Mechanic shop → found a room for a repository → train triage, builder and reviewer → the building goes closed → open → operating.
   - Demolish a room → its members are discharged and the fleet deleted, and their boxes deleted (discharge deletes everything; decided).
   - All of it in LIVE against the stub, and the read-only half on a real host in the drill.
6. **Operations work.** Needs you approve and dismiss; Scheduler, Policy, Spend, Jobs, Planner, Sentinel, Mechanic and Vault (or its link); Start all, Stop all, Up and Down (chairs excluded by default); member and room actions with claims and confirm tiers.
7. **Fast and smooth.** Doc 07's budgets and §4.3's thresholds are met. No shader compiles after warm-up. No teleports.
8. **Reviewed visually.** The §4 shot set is attached to the final M9 PR, with its "Remaining flaws" list either empty with justification or accepted by the product owner.
9. **Tested.** New parts and walks are green in ci-floor, engine suites are green in ci-shell, every new test is named in a README, and `parts.map` covers every new path.
10. **Documented and released properly.** Every behaviour change has a `changelog.d/<issue>.md` fragment. `fleet-floor/README.md`, `fleet-floor/world/README.md` and `shared/docs/roles.md` are updated. The drill leg is recorded for the release that ships it. `fleet-world/reference/` is removed, or its retention is a recorded decision.
11. **The board is honest.** The epic's issues are closed by their PRs. A human has updated #932 with what was superseded, and the Call/Cell replacement question (Q2) has a Discussion carrying M9's evidence.
