# 09: Crew integration

This document connects Fleet World to the real product. It maps every world concept to crew's source of truth and states, for each one, whether the data exists today (with the file and function or field) or is missing (with a proposed API or field). It also says where Fleet World lives in the repository, how it is served, who owns the world layout, how it is secured and polled, and how demo and LIVE modes differ.

Keywords: **MUST**, **SHOULD** and **MAY** follow RFC 2119. Line numbers are as of branch `fleet-world-spec` (VERSION `0.1.4-rc32-dev`). Where a cited line has moved, the named function or key wins.

Reference implementation: `fleet-world/reference/fleet/index.html`, called "the prototype" here. Its script block is cited as `index.html` script line N, counted from the opening of the last `<script>` element. Its placeholder data structures are `ZONES` (script line 90), `HOST` (85), `LEAD`, `SENT` and `MECH` (387 to 409), `POLICY` (410), `SCHED` (448), `SUST` (868), `ACCTS` (923), `BOARD` (110) and the world document `wData()` (1581).

Product-owner requirements that bind this document come from the saved design brief and the station standard. The source of truth for the role layering is heavy-duty/crew#940 (epic #934). Where this document and #940 disagree, #940 wins.

**Parent issue: heavy-duty/crew#932**, "floor: Fleet World — one page, a room per fleet and repository, droids, an RTS console (concept)". It is labelled `scope:fleet-floor` and `blocked`. Its dependency, #930 (the HUD), closed with PR #931. Every implementation issue and PR derived from this spec MUST cite #932. Only triage mints those issues (doc 10, M0).

---

## 0. #932's rulings, and what the prototype has since superseded

#932 records the operator's rulings from an earlier prototype step. The prototype in `fleet-world/reference/` is later, and the product owner's saved brief (2026-12-03 and 2026-12-04) supersedes some of those rulings. Where they conflict, **the later ruling wins**. This spec and doc 10 MUST be read as the current statement. The PR that lands the implementation MUST say in its body which #932 rulings changed, so #932 can be updated by a human (not by an agent comment).

### 0.1 Rulings carried forward

| #932 ruling | Where this spec covers it | Status in crew today |
|---|---|---|
| **One fleet, one repository**: a room's board is that repository's issues and PRs | §2 (room = fleet), §3.1 (sign), §3.5 (board), G21 | **Decided (product owner, 2026-12-05): enforced, one repository per fleet.** Not enforced in crew today: a fleet's `repos.txt` may list several repositories. Doc 10 M0/M1 add the enforcement. |
| ~~Seat capacity is a founding field, from 1 to 10.~~ | §3.2, §3.6, G22 | **Superseded (product owner, 2026-12-05):** every room has a **fixed 10 seats**. A fleet MAY use up to 10. Capacity is not a field and cannot be changed. Empty seats are visible and clickable, and training is refused when all 10 are taken. |
| **Training = `crew hire` (mint, start, hire)**, with costs (CPU, memory, seat) shown in a resource bar, a **queue** with progress, and **cancel for a refund** | §3.6 (Train), §4.3 (`/api/world/train`), §5.3 (progress), G9, G23 | Verbs exist (`crew up <box>` via the `create` job). The queue, the cost readout and refund semantics are missing (§3.6 "Training queue, costs and refunds"). |
| **A droid's state is where it is** (working at desk, idle wandering, asleep on its pad, paused frozen, silent frozen with a red ring and a map alert) | §3.3 | Exists (served `status`). The mapping is in §3.3. |
| **Bottom console** in the selection's colour: map (cycle idle, cycle silent, jump to last alert), selection screen, command card (hotkeys, costs, tooltips naming why a button is disabled) | §3.5, §3.6; the HUD layout in doc 08 | Page-only. The data is in §3.5. |
| **Selection levels: world → room → member, Esc up one level.** Room: its crew as cards with still miniatures, state colour, hover-highlight, seat pips, training queue. Member: live 3D portrait plus an HP-style health bar, vitals, a 24 h strip and conditions. | §3.5 (portrait, card), §3.7 (health) | Data exists: `/api/health?box=` (#899), unit `vitals`, `sessions`. The health formula is §3.7. |
| **No messaging a whole group.** A multi-selection gets Pause, Restart and Wake only. | §3.6 (multi-selection row) | Per-member actions exist. The page MUST NOT offer Message on a group. |
| **Help is first-class**: a first-steps checklist, a contextual hint line, tooltips on every command, hover tags, a `?` overlay with every control and a state legend | §3.6 (Help), doc 10 M6 | Page-only. The prototype's `CMDS` tooltip table (script line 2172) is the starting text. |
| **The phone is its own simple app**: fleets → members → member (vitals, Pause/Restart/Logs, Messages with a pinned composer). No world, map or console. | §7.4 (phones) | **Exists**: the floor's phone view from #930/#931 is exactly that. **It stays** when the desktop Call and Cell are retired (Q2, decided 2026-12-05). It is extracted into its own page (doc 10, M10), and the world hands phones to it. |
| **The operator's own 3D droid models replace the placeholders**; clips follow state | doc 04, doc 05; §7.3 (assets) | The models now exist (`reference/fleet/m/`). The #932 blocker "the operator's 3D droid models" is **resolved**. |
| "Many miniatures are still images rendered once per (droid, state) and cached; only the member portrait is live" | doc 05; §3.5 | Page-only. The key is now **(role, state)**, not (vendor, state) (§0.2). |

### 0.2 Superseded since #932

| #932 said | Now (source) | Consequence |
|---|---|---|
| Training queue slots show "a still image of the **vendor's** droid"; droids per vendor | **Droids are role-based.** The role alone selects model, paint and behaviour, and the vendor is at most card text (brief 2026-12-03: "mapped droids to ROLES, not AI providers"; coordinator correction) | §1 rule 1. Miniature cache key `(role, state)`. |
| "Rooms are fixed", one room per fleet in a world | **Rooms are buildings**: a crew building per fleet, with a closed exterior, a designed footprint, and **closed / open / operating** status (brief 2026-12-04) | §3.1, §3.3 building status. |
| (no host-level rooms; the planner was "the lead") | **Host buildings** for the three chairs: Planner HQ, Sentinel watch, Mechanic shop, each with one droid trained through the training flow (brief 2026-12-04; #938, #941, #942) | §3.4, §3.6 (Train a chair). |
| Clicking a room selects it in the world | **Locked building view**: clicking a building opens it (roof lift, cutaway), frames it, and renders it alone. One building at a time. Esc, home or empty terrain closes it. Zoom-based LOD is replaced. (brief 2026-12-04) | Doc 03 and doc 07. The selection levels become world → **building (locked)** → member. |
| An abstract world floor | **The planet and its biome**: generated alien terrain, seeded, with one data-driven biome now and an admin pick at bootstrap later (brief 2026-12-04) | §6.2, doc 02. |
| "A live 3D portrait" | **The video-call portrait**: the live render styled as a video call (signal bars, call timer), not CCTV | §3.5, doc 05. |
| "Seat capacity is a field, 1 to 10. A room has exactly that many desks." | **Every crew building is the same standard room with 10 seats** (station standard, v4 to v6). | **Decided (product owner, 2026-12-05):** fixed at 10. A fleet uses up to 10 members. There is no capacity field and no way to change it. The prototype's `found()` seat argument (script line 2097) is dead and MUST NOT become a field. |
| "There is no Call page and no Cell page" | **Confirmed and in scope (product owner, 2026-12-05, Q2 = B): Fleet World is the new floor.** It replaces the Call and the Cell as the floor's desktop page. The phone app stays as its own simple app. | §7: the world is served at `/`. During development it is previewed at `/world/`. Doc 10 M10 retires the 2D desktop views, with a parity checklist, redirects, and removal of dead code and tests. |
| "The prototype already loads a dropped .glb" | Drop-in GLB loading is a developer affordance, not a product feature. Assets ship vendored and role-named (§7.3). | MUST NOT ship as an operator feature in v1. |

### 0.3 #932's "Blocked on" and "Open" items

| #932 item | Disposition |
|---|---|
| Blocked on: the one-fleet-one-repository roster rule ("needs its own issue") | Doc 10 **M0** (a Discussion, then triage mints the issue) and **M1** (enforcement, G21). |
| Blocked on: the operator's 3D droid models | **Resolved**: the role droids and buildings in `reference/fleet/m/`. Doc 10 M2 vendors them. |
| Blocked on: #930 / PR #931 (the HUD) | **Resolved**: #930 is closed by #931. Its console, Messages and health work carry over: the world reuses the same endpoints, and the Cell's tabs move into the world's member console (§7.5). |
| Open: what a room shows when its fleet runs on another host | **Decided 2026-12-05 (Q14):** not drawn. A crew service is one machine (#822), and multi-host is a separate epic. |
| Open: whether the floor keeps the 2D room art once droids are 3D | **Decided 2026-12-05 (Q2, Q10):** no. The world replaces the Call and Cell, and their 2D canvas art (the vendor robots and rooms) is removed in doc 10 M10. |
| Open: how the poll maps onto droid positions without jitter (state changes become walks) | Answered in §5.2 (a diff by box; a behaviour change animates as a walk; no teleport after first load). An acceptance criterion in doc 10 M4. |

---

## 1. Ground rules

1. **The role picks the droid. The vendor never does.** The member's role (triage, builder or reviewer; for the host chairs, planner, sentinel or mechanic) alone selects the droid model, paint, glow and behaviour. The vendor (`claude`, `codex`, `grok`, `kimi` or an operator profile) MUST NOT affect any visual or behavioural property. At most it is a text detail on the member card (for example "claude · opus"). The page MUST NOT infer a role from a vendor, a box name or anything else (§3.2).
2. **This reverses the existing floor's rule, and the retirement resolves it.** Today's fleet-floor draws vendor-specific units: "**claude** an armored humanoid, **codex** a 6-legged spider, **grok** a floating astronaut, **kimi** a hovering screen-face drone" (`fleet-floor/README.md`, "The four vendors render as distinct units"). `shared/docs/roles.md:19` says tactics droids are drawn "in their vendor's colour", and `:22` says the mechanic wears "claude's droid until its own art lands".
   - Fleet World replaces the Call and the Cell (Q2, decided 2026-12-05), so those vendor units are **retired with them** (doc 10 M10). There is no long-term conflict to manage, and no separate role-droid update of the old views (Q10).
   - Until M10 lands, the old views keep their art unchanged. No milestone edits them except to remove them.
   - The phone app keeps no vendor art. If it shows a picture of a member, it uses the role still (§3.2).
   - The delivery MUST update `shared/docs/roles.md`'s Embodiment column to the role droids.
3. **A view over crew, with no economy of its own.** Everything shown in LIVE mode MUST come from a collector endpoint. The page MUST NOT simulate findings, sessions, spend or progress in LIVE mode. The prototype's `sustTick` (script line 893), `spendOf` (926) and the training timer `TRAIN_S` (29) are demo-only.
4. **The CLI's verbs, not a new flow.** Every mutating world action MUST end in an existing `crew` verb or collector action, or in a new one specified here. The floor's principle holds: "the floor adds no flow of its own" (`fleet-floor/README.md`, "The CLI's verbs, from the floor").
5. **The collector decides; the page does not re-derive.** Verdicts such as `hired`, `ping.wedged`, `status` and building status inputs are served. The page MUST NOT recombine ingredients into its own rule (see the #486 commentary in `fleet-floor/server/floor/fleet.py:376-392`).
6. **Naming follows #940.** The prototype still uses `lead` internally (`CHT={lead:"planner"}` at script line 159, `BT.planner.chair:"lead"`, the commands `sellead` and `restartlead`). The rebuild MUST say `planner` everywhere: identifiers, routes (`/api/planner`), labels and keys (`PLANNER_*`).

---

## 2. Vocabulary bridge

The words overlap between the world and crew, and three of them collide. Implementers MUST use this table.

| World term | Crew term | Notes |
|---|---|---|
| **Room**, crew building | **fleet** (a project fleet: one directory in the service's index, `/var/lib/crew/fleets/<id>/`, holding a `fleet.roster`) | `floor/fleets.py:list_fleets()` (lines 51-64). The world's "room" is a whole fleet. |
| Room id (sign text) | fleet id | `RE_FLEET_ID = ^[a-z][a-z0-9-]{0,29}$` (`floor/fleets.py:15`). |
| Room repository | the **one** work entry of the fleet's `repos.txt` (the work registry) | `server.py:_registry_repos()` (around line 517); `floor/registry.py` `KINDS["work"]`. One repository per project fleet, enforced (Q1, decided 2026-12-05). A legacy fleet with several entries is drawn closed with "needs one repository" (§3.1). |
| Host building | **chair fleet**: the reserved fleet `planner`, `sentinel` or `mechanic` | `cli/crew:chair_cmd` (3922-3981); `floor/front.py:fleets_listing()` marks `chair` (lines 154-159). |
| **Droid** | **member**: one roster line, one box | `floor/roster.py:read_roster()` (162-191). |
| Droid role | the roster line's role column: **one role per member** (Q3, decided 2026-12-05) | It is served as the key **`room`** in the unit record, a legacy name (`roster.py:186`). See §3.2. |
| Seat or slot (0 to 9, with its colour) | *none* | Missing. It is world state (§6.3). |
| "Room" in fleet-floor's Cell ("click any unit to zoom into its full room") | a member's console | Not the world's room. The Cell is retired in doc 10 M10, and this sense of "room" goes with it. |

---

## 3. Mapping tables

Each row gives the world concept, the crew source of truth, its status (**exists**, **partial** or **missing**) and the contract. Proposed endpoints are specified in §4.

### 3.1 Places: the host, rooms and buildings

| World concept | Crew source of truth | Status | Contract |
|---|---|---|---|
| The planet, the host | The crew service on one machine (#822); one floor front per host | exists | The world is **host-wide**. One world per crew service. |
| Host name (HUD "dev-server-1") | none served | missing | Add `host.name` (`socket.gethostname()`) to `GET /api/world/state`. |
| Crew building, one per project fleet | `list_fleets()` (`floor/fleets.py:51`) and `GET /api/fleets` → `fleets_listing()` (`front.py:141-160`): `id`, `dir`, `home`, `url`, `members`, `schedule`, `planner`, `chair` | exists | Project fleets are those with `chair == ""`. |
| Room sign: id and **its one repository** (#932) | fleet id; the work entries of `repos.txt` | partial | `fleets_listing` does not carry repositories. `GET /api/world/state` MUST add `repos: [...]`, using the same parser as `_registry_repos()`. Under #932's rule a project fleet has exactly one. A fleet with zero or several entries (legal in crew today) is drawn **closed** with a "needs one repository" plate until the rule lands (G21, doc 10 M1). Chair fleets are exempt: their home is the first entry. |
| Room colour | none | missing | World state: `buildings[].color` from a fixed palette of 8 saturated colours (the prototype's list in `found()`, script line 2095). It is assigned at placement, persisted, and unique while free colours remain. |
| Planner HQ, Sentinel watch, Mechanic shop | chair fleets `planner`, `sentinel`, `mechanic` (`chair_cmd`, `cli/crew:3922`) | exists | A host building exists in the world layout. Its droid exists only if the chair fleet's roster has its member. |
| Empty lot / free terrain | none | world-only | Placement is a layout concern (doc 06). |
| Unplaced fleet (a fleet with no building in the layout) | a fleet in `list_fleets()` that is absent from `world.json` | world-only | The Rooms panel MUST list it under "Not on the map" with a **Place** action. The page MUST NOT auto-create crew fleets from layout entries, nor delete layout entries without the operator. |
| Orphan building (in the layout, but its fleet is gone) | a `world.json` building whose `fleet` is not in `list_fleets()` | world-only | Draw it **closed** with an "abandoned" plate, offer **Clear lot** (a layout-only removal), and keep it until the operator acts. |

### 3.2 Droids: member, role and vendor

| World concept | Crew source of truth | Status | Contract |
|---|---|---|---|
| Droid identity | roster line → unit record `box` (`units.py`, `unit_defaults()` 674-754 plus the roster keys) | exists | `box` is the droid's stable id. A box name is unique on the host (incus), so it is unique across fleets. |
| **Droid role → model, paint, behaviour** | roster column 3, read by `read_roster()` as **`room`** (`roster.py:186`); the save path accepts `roles` or `room` and splits on `,` (`roster.py:314-316`) | **partial** | The role is explicit per member, so the world MUST NOT infer it. **One role per member (Q3 = B, decided 2026-12-05).**<br>• Crew MUST refuse a roster line with more than one role in a **project** fleet, in `roster_set` (`roster.py:455`), in the CLI's roster readers (`crew new`, `crew up`, `crew hire --role`), and in `registry`-adjacent validation. The refusal names the line.<br>• Existing multi-role lines are **reported** (by `crew status`, and as a unit `role_error`) and **drawn with a warning** until fixed.<br>**Fields:** every unit record in `/api/fleet` and `/api/world/state` gains:<br>• `role`: the line's single role, when it is a droid role for the fleet kind (crew fleet: triage, builder, reviewer; chair fleet: its chair);<br>• `roles`: the column as written, for the report;<br>• `role_error`: `""`, `"multi-role"` or `"unknown-role"`.<br>When `role_error` is set, `role` is `null`.<br>**Drawing:** a member with `role: null` takes its seat as a neutral, role-less **hologram placeholder** with a warning plate ("one role per member: fix its roster line" or "role X has no droid"). It never gets a droid chosen by heuristic. `room` stays for compatibility. |
| Droid models | doc 04 (role → asset) | world | builder → builder body, reviewer → reviewer body, triage → triage body, planner → ADMIRAL LD-01, sentinel → the squid-hunter sentinel, mechanic → the mechanic. Asset files that still carry vendor names (`c7_*`, `codex_*`, `grok_*` textures in `reference/fleet/m/`) MUST be renamed by role when vendored (§7.3). |
| Vendor (agent profile) | roster column 2 → unit `agent`; the live engine's reading is `agent_actual` | exists | **Card text only**, for example "agent: codex". No colour, model, paint, clip or sound may depend on it. The prototype's `VC`/`VCS` vendor palette (script lines 25-26) MUST NOT be ported. |
| Model (`opus`, `sonnet`…) | `model=` token → `read_roster()` `model` (`roster.py:182`); offered models are in `GET /api/roster` `models` (#915) | exists | Card text, next to the vendor. |
| Box size | `size=` token (`roster.py:184`); `GET /api/host` `boxes[]` (`cli/crew:cmd_host`, 3844) | exists | Card text. A pending resize shows "PENDING". |
| Slot (seat 0 to 9) and its colour | none | **missing** | World state (§6.3): `seats[<fleet>][<box>] = <slot>`, assigned on training or first sight, persisted, stable. The slot colour shows on the name label, floor ring and cubicle wash only, never on the body (station standard). |
| Triage at the front desk (at most one per room) | none (crew does not cap triage per fleet) | world rule | Slot `desk` is reserved for the fleet's **first** triage member. A second triage in a roster is drawn in a cubicle with a card warning "a room holds one triage at its desk". The world's training action MUST refuse a second triage (§3.6). |
| Room capacity: **fixed 10** (decided 2026-12-05) | none (crew does not cap a roster) | world rule | Every room has 10 seats (desk + 9 cubicles). There is no `FLEET_SEATS` and no capacity field. The world refuses training when 10 are taken. A roster longer than 10 is legal in crew: the world MUST NOT hide those members. They appear in an "overflow" strip on the building card and in the Rooms panel, without a droid. |
| "Deployed, not declared" | unit `hired: yes / no / unknown` (`units.py:741`, #204) | exists | `hired == "no"`: no droid. The seat shows "not created" (or **training**, if a create job for that box runs; §3.6). `yes` or `unknown`: draw the droid. The rule is the floor's, not re-derived. |

### 3.3 States: droid behaviour and building status

The collector serves three facts per unit: `state` (`working`, `idle`, `held`, `asleep`, `suppressed`, `offline`; assignments at `units.py:838-1263`), the one-word **`status`** from `health_status()` (`units.py:867-889`: `working`, `stuck`, `idle`, `waiting`, `limited`, `suppressed`, `auth`, `silent`, `asleep`, `held`, `offline`), and `intent` (`on-duty`, `stopped`, `paused`, `off-duty`, #898). Plus `ping.wedged` and `hired`.

The world has six droid behaviours (doc 05): **working** (Working clip at its bench, cubicle lit), **idle** (wanders and visits props; never in its pod), **asleep** (in its pod, Sleep clip, emissives dimmed), **held** (frozen in place, desaturated, "paused" plate), **silent** (Death clip, lies still, red ring) and **training** (progress bar on the seat).

The droid behaviour MUST be derived from `status`, with `intent` and `ping.wedged` as overrides, in this order (first match wins):

| # | Condition (served fields) | Droid behaviour | Badge or plate on the label |
|---|---|---|---|
| 1 | `hired == "no"` and the box is in the training queue (`GET /api/world/train`) or its create or hire job is running (`GET /api/jobs` `current.box`) | **training** | its phase (§5.3): place in line, or the job's last line and elapsed time |
| 2 | `hired == "no"` | no droid; seat "not created" | none |
| 3 | `ping.wedged == true` | **silent** | `UNREACHABLE` (the served `note`) |
| 4 | `status == "silent"` | **silent** | `SILENT` |
| 5 | `status == "offline"` and `intent` in (`stopped`, `off-duty`) | **held** | `STOPPED` / `OFF DUTY` |
| 6 | `status == "offline"` (any other) | **silent** | the served `note` (for example "stopped — crew up starts it") |
| 7 | `status == "held"` or `intent == "paused"` | **held** | `PAUSED` / `HELD` plus `note` |
| 8 | `status == "stuck"` | **working** | `STUCK` (amber), with `lock.held` against `lock.bound` |
| 9 | `status == "working"` | **working** | current `cur.kind` / `cur.key` as the caption |
| 10 | `status == "limited"` | **asleep** | `LIMITED until <reset>` |
| 11 | `status == "auth"` | **held** | `LOGIN NEEDED` (`authfail`) |
| 12 | `status == "asleep"` | **asleep** | the scheduler's reason, if any (`/api/policy` `sched`) |
| 13 | `status` in (`idle`, `waiting`, `suppressed`) | **idle** | `WAITING ON A HUMAN` / `SUPPRESSED` for the non-idle ones |

Additional rules:

- `source == "stored"` (`units.py:711-716`): draw as above, plus a "last seen <stored_at>" plate. The droid MUST NOT animate as working on a stored reading. Downgrade **working** to **idle**.
- `stopping == true`: keep the current behaviour and add a `STOPPING` plate.
- A collector that is stale (two missed polls) MUST freeze every droid in its last pose and put the page-wide **STALE** badge up, as `setStale()` does in `fleet-floor/src/app.js:1874-1883`. It MUST NOT keep droids "working" as if live.
- The prototype's five states (`SC`/`SWORD`, script lines 27-28) are a subset. The rebuild MUST use this table, not the prototype's.

**Building status** (product-owner rule) is computed by the page from served facts, per building, with "staffed" meaning `hired != "no"` and droid role present:

| Building | closed | open | operating |
|---|---|---|---|
| Crew building | lacks at least one of {triage, builder, reviewer} among staffed members | staffed, and no member with behaviour **working** | at least one staffed member with behaviour **working** |
| Planner HQ / Sentinel watch / Mechanic shop | chair fleet missing, or its member is not staffed | staffed chair, not working | chair is working |
| any | under construction or being demolished → no status (the construction or demolition state of doc 03) | | |

Silent and held members count as staffed (they are hired). A building whose every staffed member is **silent** SHOULD additionally show the red alert beacon (doc 03), so trouble reads from the home view.

### 3.4 The host chairs

| World concept | Crew source of truth | Status | Contract |
|---|---|---|---|
| Planner droid in Planner HQ | the member of fleet `planner` (`cli/crew:cmd_planner` 3914, `chair_cmd`); its unit in `/f/planner/api/fleet` | exists | Role `planner`, body ADMIRAL LD-01, brass. Cigar smoke is page-side. |
| Planner "doing" line, plans, proposals, decisions | `GET /api/planner` → `floor/planner.py:snapshot()`: `present`, `member`, `home`, `fleet_url`, `proposals[]`, `decisions[]` (lines 78-83) | exists | Card and **Planner** window. Plans (`plan` label) and Cross-repo escalations are not served: see the next row. |
| Planner plans, cross-repo routes, digest (prototype windows `win:plans`, `win:escalations`, `win:digest`, script line 2179) | none served | missing | `GET /api/planner` SHOULD add `plans[]` (issues labelled `plan` in its home, with child counts) and `cross_repo[]` (issues labelled `cross-repo` across the project fleets' repos, read through the engine App). Until then those windows MUST be absent, not faked. |
| Planner approve | `POST /api/planner/approve {"number"}` (`planner.py:approve`, 99-125) | exists | Mutating. |
| Sentinel droid in Sentinel watch | member of fleet `sentinel` (`cmd_sentinel`, `cli/crew:3987`) | exists | Role `sentinel`, red `#ff3030`. |
| Sentinel's gauges or screens (the instruments) | `crew sentinel --json` → `GET /api/sentinel` → `queue.py:sentinel()` (143); detectors in `floor/sentinel.py` (docstring 17-29, `flag()` 83-87) | exists | One gauge per detector kind, lit by open findings of that kind. |
| Finding | `{id: "kind:subject", kind, subject, fleet, severity: warn/critical, what, evidence, needs_human, since, …}` (`sentinel.py:83-87`) | exists | Prototype `SUST.findings[]` fields map as: `kind`→`kind`, `subj`→`subject`, `sev`→`severity`, `ev`→`evidence`, `opened`→`since`, `fleet`→`fleet`. The prototype's `F-101` ids are fake: use `id`. |
| Finding kinds | `limited`, `budget-spent`, `dying-at-launch`, `silent`, `held-long`, `unreachable`, `board-unreadable`, `over-budget`, `spend-spike`, `account-near-limit` (`sentinel.py:17-29`) | exists | The prototype's `FK` captions (script line 867) MAY be reused as tooltips. |
| Cleared findings | `<state>/sentinel/log.jsonl` (`queue.py:dismiss` writes there; the sentinel pass moves cleared findings to the log) | partial | Not served. `GET /api/sentinel` SHOULD add `cleared[]`: the last 8 `cleared` events. |
| **Diagnosis** (the prototype's `f.diag`: `what`, `checked`, `ruled`, `verdict`, `remedy`/`note`, script lines 870-877) | an issue in the sentinel's home titled `diagnosis: <finding id>`, labelled `diagnosis` plus a verdict label `no-action`, `needs-action` or `needs-human` (`shared/prompts/sentinel.txt:8-11`) | **missing** | Proposed: `GET /api/sentinel/diagnoses` (§4.5) reads open and recently closed `diagnosis` issues in the sentinel's home through the engine App, cached 60 s, and returns `{finding, number, url, verdict, title, updated, excerpt}`. The page MUST NOT parse checked/ruled lists out of prose. It shows the excerpt and links to the issue. |
| Mechanic droid in Mechanic shop | member of fleet `mechanic` (`cmd_mechanic`, `cli/crew:3989`) | exists | Role `mechanic`, ochre shell, green `#3cff64`. |
| **Remedy** (the prototype's `f.rem`: `action`, `state` proposed/running/done/dismissed) | the mechanic's comment line `crew-action: <act> <box> …` on a diagnosis it labels `remedied` (`shared/prompts/mechanic.txt:8-17`). The host runs it in `remedy_pass` (`shared/lib/host/sched.sh:605-648`) once the issue is `approved` (or at once under `MECHANIC_AUTONOMY=ring1`), then comments, labels `done` and closes on success. Refusals are labelled `done` with a comment (`remedy_refuse`, 650-654). Vocabulary: `hold`, `restart`, `restage`, `drain` | **partial** | Waiting remedies are in `GET /api/queue` (`queue.py:snapshot` 70-104, `source: "mechanic"`). The full remedy history is not served. Proposed: `GET /api/mechanic/remedies` (§4.5) → `{number, url, action, box, state: proposed / approved / done / refused / failed, updated}`, with state derived server-side from the labels and the host's last comment. |
| Mechanic autonomy | `MECHANIC_AUTONOMY` (`propose` or `ring1`) in `host.conf` (`shared/lib/host/policy.sh:31-33`) | exists | In `/api/policy`. The mechanic's card shows it. |
| Chair "never stopped" | the scheduler never stops a chair for room or idleness (`shared/docs/roles.md:24-33`) | exists | Host **Stop all** and **Down** MUST **include** the chair fleets (product owner, 2026-12-05). They are the operator's explicit host-wide actions, unlike the scheduler's automatic stops. |
| Foreman (0.1.5) | not built (`roles.md:98-101`) | future | No droid and no building. When it lands, a projection in every view. Out of scope. |

### 3.5 HUD panels

| Panel / item | Crew source of truth | Status | Contract |
|---|---|---|---|
| **Needs you** (top of every dock and in the Host window) | `GET /api/queue` → `queue.py:snapshot()`: `items[] {source: planner / mechanic / sentinel, kind, ref, repo, title, url, at, actions}`, `errors[]` | exists | Approve → `POST /api/queue/approve {source, ref}`. Dismiss is a real reject for every source (Q7 = B, decided 2026-12-05).<br>**Today:** only sentinel findings can be dismissed (`POST /api/queue/dismiss {ref}`). Planner proposals and mechanic remedies have no dismiss (`queue.py:107-116`).<br>**New:** `POST /api/queue/reject {source, ref, reason?}` and the CLI verb `crew queue reject <source> <ref> [--reason <text>]` (§4.5). Semantics per source:<br>• **planner** proposal: label `rejected`, comment "Rejected by <actor>: <reason>", close.<br>• **mechanic** remedy: label `rejected` and `done`, comment, close. `remedy_pass` already skips `done` (`shared/lib/host/sched.sh:613-614`), so the host never runs it. The diagnosis's finding stays open until it clears.<br>• **sentinel** finding: the existing acknowledgement (`queue.py:dismiss`), until it clears and opens again.<br>The Dismiss button MUST appear on all three, and every reject is journalled with the actor. |
| Needs you ordering | newest first (`queue.py:103`) | exists | The prototype sorts critical first, then mechanic, sentinel, planner (script line 909). The page MAY re-sort for display, critical first. |
| **Rooms** panel (one row per room: id, members/seats, working, silent) | per-fleet unit lists | partial | `GET /api/world/state` (§4.1) carries every fleet's units, so the page counts. |
| Room board ("ready", "prs", "merged" counts; `BOARD` list) | per unit: `queue[]` (the last tick's detected work, `units.py:690`); merged per repository in 7 d: `GET /api/flow` (`crew flow --json`, #948) | partial | Ready issues and open PRs per repository are not served. Proposed: `GET /api/world/boards` (§4.6), engine App, cached 5 min: `{repo: {ready, open_prs, items: [{number, title, kind}] (≤ 8)}}`. Until then, show the union of the members' `queue[]`, labelled "detected last tick". |
| **Activity** (one room: `Z.feed`; host: `FEED`) | fleet-floor derives it client-side from new `sessions[]` / `cur` per poll (`app.js:liveTicker`, 1812-1830); journals `.jobs-journal.log`, `.roster-journal.log`, `.credentials-journal.log`, `.registry-journal.log`, `.panel-journal.log`; sentinel `log.jsonl`; the host job log | partial | Proposed: `GET /api/world/activity?since=<cursor>` (§4.4), one merged host-wide feed. Until then the page MUST derive session events as `liveTicker` does, and MUST NOT invent events. |
| **Host**: CPU | `GET /api/host` → `crew host --json`: `host.cpus`, `allotted.running.cpu`, `allotted.all.cpu` (`cli/crew:3857-3874`); cached 20 s (`hostroom.py:23`) | exists | Bar = `allotted.running.cpu` / (`host.cpus` × `HOST_CPU_RATIO_PCT`/100). Tooltip notes that allotted is not used. |
| **Host**: MEM | `/api/host` `host.memory_bytes`, `memory_available_bytes`, `allotted.running.memory_bytes`; the budget is in `/api/policy` `sched` (`memory.awake_bytes`, `budget_bytes`; the sentinel reads `sched/last.json`, `sentinel.py:93-97`) | exists | Bar = awake bytes / budget bytes. Over budget → red, matching finding `over-budget`. |
| **Host**: SEATS | none | derived | used = drawable members across project fleets; total = 10 × placed crew buildings. Page-computed. Chairs are not counted. |
| **Host**: POOL | `/api/host` `host.pool {name, total_bytes, used_bytes}`; `null` when unreadable from the account | exists | `null` → the bar shows "not readable" and is not zero. |
| Selected droid's **video-call portrait** | the unit record; three.js render (doc 05) | exists (data) | The overlay reads unit `status`, `cur`, `up`, `ping.ms` (signal bars), `note`. The "REC" / "LIVE" dot follows the page mode, not a fake. |
| Droid card and member console | unit record; `/api/health?box=` (24 h by status, #899); `/api/logs?box=`; the Cell's tabs (Live, Health, Size, Logins, Scope, Settings, Logs, Messages) over their existing endpoints | exists | Vendor and model as text (§3.2). The Cell is retired (Q2), so its tabs move **into** the world's member console (§7.5). There is no "Open console" link to an old page. |
| **Spend** window | `GET /api/spend` → `crew usage --json` (`store.py:spend`, 1058-1150): `by_fleet`, `by_member`, `by_kind`, `by_account`, `daily`, unpriced counted apart | exists | **Gap:** no `by_role`, which the prototype groups by (`SPV.g`, script line 931). The page MAY derive it by joining `by_member` with roster roles. Proposed `by_role` in `store.spend` for exactness. |
| Account weekly limit (`ACCTS`: week, last-hit, then, lim) | `GET /api/pressure` `accounts` (`pressure.py:231-260`): this week's tokens against the week it last hit its limit | exists | Primary reading. The weekly limit matters more than dollars (brief). |
| **Scheduler** window (awake, queue, why) | `GET /api/policy` → `crew policy --json` `sched` (#935, #936) | exists | Read-only. The host ticks every 5 min (`TICK_S = 300`, `floor/__init__.py`). |
| **Policy** window | `GET/POST /api/policy` (`policy.py:snapshot`, `set_values`); keys in `POLICY_KEYS` (`policy.sh:36`) | exists | POST `{"set": {KEY: VALUE}}` is mutating and host-wide. The prototype's `PGROUPS` grouping (script line 999) MAY be reused. |
| **Jobs** window | `GET /api/jobs` (`jobs.py`), `?id=` | exists | Host-wide running job, per-fleet recent jobs. |
| **Vault** | `GET /api/engine` (App status), `GET /api/pool` (credential pool), `GET /api/credentials` (per member, kinds only) | exists | Never shows a secret. Mutations are the floor's existing `credentials-set`, `pool-*` and engine routes. Because the Call is retired (Q2), the world MUST re-draw Vault itself (§7.5 parity). Linking to an old tab is allowed only as a temporary step before M10. |
| Toasts | action replies and the activity feed | exists | No toast without a served event in LIVE mode. |
| Minimap | world layout plus building status | world | Doc 06 and doc 03. |

### 3.6 Commands panel and world-builder actions

Scope is **H** for host-wide, **F** for one fleet, **M** for one member. "Mutating" means the action changes state on the host, a box or GitHub. Every mutating action MUST go through the confirm rules of §8.

| Command (key) | Scope | Crew action today | Status | Mutating | Contract |
|---|---|---|---|---|---|
| **Needs you** (N) | H | `GET /api/queue`, approve and dismiss | exists | approve and dismiss: yes | See §3.5. |
| **Scheduler** (H) | H | `GET /api/policy` `sched` | exists | no | |
| **Policy** (P) | H | `GET/POST /api/policy` | exists | POST: yes | |
| **Spend** (Y) | H | `GET /api/spend`, `GET /api/pressure` | exists | no | |
| **Jobs** (J) | H | `GET /api/jobs` | exists | no | |
| **Planner** (L) | H | select the planner droid; `GET /api/planner` | exists | no | |
| **Sentinel** (I) | H | select the sentinel droid; `GET /api/sentinel` plus the proposed diagnoses | partial | no | |
| **Mechanic** (M) | H | select the mechanic droid; `GET /api/queue` (waiting remedies) plus the proposed remedies | partial | no | |
| **Vault** (K) | H | `/api/engine`, `/api/pool`, `/api/credentials` | exists | yes (set, rotate, assign; engine App) | A world window, at parity with the Call's Vault tab before M10 retires it (§7.5). |
| **Help** (?) | page | none | world | no | Client-only. |
| **New room** (E) | H | `POST /api/fleets {"id"}` → `crew init --fleet <id>` (`front.py:create_fleet`, 198-222); then `POST /f/<id>/api/command {"action":"registry-set","kind":"work","entries":["owner/repo"]}` (`actions.py:261`); then `PUT /api/world` adds the building | exists in parts | yes | Proposed composite: `POST /api/world/rooms` (§4.3). The id is derived from the repository name, validated against `RE_FLEET_ID`, and MUST NOT be `planner`, `sentinel`, `mechanic` or `default`. |
| **Start all** (S) | H | per fleet: `POST /f/<id>/api/command {"action":"start-all"}` (`actions.py:681`) | exists per fleet | yes | Host-wide = every project fleet in turn. Proposed `POST /api/world/command {"action":"start-all"}` (§4.3) so the page does not orchestrate N requests. |
| **Stop all** (X) | H | per fleet: `stop-all` (`force: true` optional) | exists per fleet | yes | MUST include the three chair fleets (decided 2026-12-05). The scheduler still never stops chairs automatically (`roles.md:26-33`); this is an explicit operator action. Confirm dialog listing the chairs. |
| **Up** (U) | H | `POST /api/jobs {"verb":"up","plan":true}` then `{"confirm"}` per fleet (`jobs.py` `VERBS`, 85-92) | exists per fleet | yes | One job at a time per host, so host-wide Up is sequential. Proposed: job verb `up-all` (§4.3), one plan covering every fleet. Until then, Up acts on the selected room only, and the host button is disabled with the reason. |
| **Down** (D) | H | `POST /api/jobs {"verb":"down"}` per fleet | exists per fleet | yes | Same as Up. MUST include the chairs (decided 2026-12-05). |
| Room **Start** / **Stop** / **Wake** | F | `start-all` / `stop-all` / `wake-silent` on `/f/<id>/api/command` | exists | yes | |
| Room **Board** | F | §3.5 | partial | no | |
| Member **Pause / Resume** | M | `POST /f/<id>/api/command {"action":"pause" or "resume","box"}` → `crew pause/resume` (`actions.py:541`, `member.py`) | exists | yes | |
| Member **Restart** | M | `{"action":"restart","box","mode":"graceful" or "force"}` (#486) | exists | yes | The page MUST send the `mode` it showed the operator, taken from `ping.wedged`, as the floor does. |
| Member **Stop / Start** | M | `crew stop` / `crew start` through `/api/command` (#898) | exists | yes | |
| Member **Message** | M | `{"action":"message","box","prompt"}` | exists | yes (starts a session) | One message at a time per member, as in the floor. |
| Chair **Restart** | M | the same restart, on the chair fleet's path `/f/<chair>/api/command` | exists | yes | |
| **Train a member** (B, V, T in a room) | F | 1. `GET /f/<id>/api/roster` (etag); 2. `POST /f/<id>/api/command {"action":"roster-set","members":[…+new line],"etag"}` (`roster.py:roster_set`, 455); 3. `POST /f/<id>/api/jobs {"verb":"create","box","plan":true}` then `{"confirm":<plan id>}` → `crew up <box>`: created, started, hired; 4. credentials: `pool-assign` if the pool has a matching entry, else the operator logs the box in (Credentials panel / `box shell`) | exists in parts | yes | Proposed composite: `POST /api/world/train` (§4.3). The training dialog MUST ask for the **role** (from the button), the **agent** (vendor; a text choice from `GET /api/roster` `agents`), the **model** (`models`), the **size** and the box name (default `<fleet>-<role>[-n]`), and SHOULD offer a pool entry. The prototype's round-robin vendor (`train()`, script line 2083) MUST NOT be ported. The seat is reserved when the item is enqueued (see the queue below). The training bar shows the job's phase (§5.3), not a timer. **Training is done when the box is created, set up and hired** (`hired == "yes"`; Q5 = A, decided 2026-12-05). The droid then stands at its seat as **LOGIN NEEDED** (§3.3 row 11) until a human logs it in through Vault or `box shell`. Login is not a training phase. Refusals: no free seat (10), a second triage, a building under construction. A busy job slot is not a refusal: the item waits in the queue. |
| **Train a chair** (empty host building) | H | `crew planner init` / `crew sentinel init` / `crew mechanic init` (`chair_cmd`), then `crew --fleet <chair> up <name>`, then credentials | **missing** on the floor | yes | Proposed: job verb `chair-init` with `{chair, agent, size, repo, login?}` (§4.3), followed by the ordinary `create` job on `/f/<chair>/`. Refused when the chair already has a member ("one per building"). Unlock order (doc 06): Planner HQ, then Sentinel watch, then Mechanic shop. |
| **Cancel training (refund)** | F | none for a queued item; a running `create` job cannot be undone in place | **missing** | yes | See "Training queue, costs and refunds" below. |
| **Multi-selection** (box-select or Select the crew, A) | M × n | per-member `pause`, `restart`, `wake-silent` | exists per member | yes | #932: a group gets **Pause, Restart and Wake only**. Message MUST NOT be offered to a group. Each member is its own action and claim (#766), and the console shows one result row per member. |
| **Construct a building** | H | world layout only (`PUT /api/world`); a crew building is constructed *for* an existing fleet or with **New room** | world | layout only | The construction animation is presentational (doc 03). The fleet exists when `POST /api/fleets` returns, not when the animation ends. |
| **Demolish a crew building** | F | 1. if it has members, **discharge** each (below); 2. delete the fleet: **missing**; 3. `PUT /api/world` removes the building | **partial** | yes, destructive | **Decided 2026-12-05 (Q6): demolish deletes the fleet.** It is not archived. To get it back, the operator places the building again and founds a new fleet.<br>• Demolish normally happens on an **empty** building (typically still under construction), so nothing is discharged.<br>• Discharge is the **escape hatch** for a building that still has droids. The dialog lists each member that will be discharged, and its box deleted.<br>• Proposed CLI verb `crew fleet rm <id>`. It deletes `fleets/<id>/` (the roster, `fleet.conf`, `repos.txt`, its store, its journals) and stops its child floor. It refuses while the roster still names a member, a chair id without `--chair`, or while the fleet holds an action or a job. `fleet_dirs` and `list_fleets()` stop listing it.<br>• `POST /api/world/demolish` (§4.3) runs discharge, then `fleet rm`, then the layout removal, behind the typed-name confirmation. The demolition animation plays after the deletions succeed (brief: discharge first, then the animation). |
| **Demolish a host building** | H | discharge the chair member (below), then `crew fleet rm <chair> --chair`, then the layout removal | **missing** | yes, destructive | **Decided 2026-12-05 (Q8 = A): allowed, the same as a crew building.** It deletes the chair droid's box and its fleet.<br>• It MUST require typing the building's chair name.<br>• Host buildings are demolished in **reverse build order**: the Mechanic shop first, then the Sentinel watch, then Planner HQ. A host building is refused while a host building built after it still stands, with the reason ("demolish the Mechanic shop first").<br>• The confirm MUST say what stops working: no planner proposals, no diagnoses or no remedies until a new chair is trained.<br>• Rebuilding follows the normal unlock order (doc 06). |
| **Discharge one member** | M | `crew unhire <box>` (claims back to the board), then the new **`crew box rm <box>`**, then `roster-set` without the line, then the seat is freed | **missing** (`box rm`) | yes, destructive | **Decided 2026-12-05 (Q6): discharge deletes the member's box and everything belonging to it.** That means the box and its data, its snapshots, its pool assignment, its roster line, its registry overrides (`repos.d/<box>.txt`) and its seat.<br>• Crew deletes no box today ("Nothing is ever deleted", `examples/fleet.roster` header; off-roster boxes are reported and left alone). So this needs the new verb `crew box rm <box> [--logout]`.<br>• `crew box rm` unhires if needed, stops the box, deletes it and its snapshots through `box` (the box CLI's own delete verb, run as the `crew` account), removes the roster line (journalled), the pool assignment and the overrides, and keeps the fleet's store rows (history, spend) as history.<br>• It refuses a box that is not on any fleet's roster on this host, and a box that holds an action.<br>• The world's confirm requires the box name typed. The host's store keeps its sessions and spend for the Spend window. |
| **Load demo host** (start screen) | page | none | in-app demo | no | Kept as part of the app (Q12, decided 2026-12-05). In LIVE mode it opens a **sandboxed preview**: demo data, a DEMO badge, every action simulated, and nothing written to `/api/world` or crew. Leaving it returns to the host's world unchanged (§9). Next to it, LIVE offers **Arrange automatically**: it places every unplaced fleet and chair on free terrain, writing the layout only. |

#### Training queue, costs and refunds (#932)

#932 rules that training works like training an RTS unit: it costs host resources, it queues with progress, and it can be cancelled for a refund. Crew has the verb but none of the queue.

- **Costs (exists, derived).** A member's box size is its `size=` token, or its role conf's default (`shared/conf/roles/<role>.conf`, "Box resources for `crew new`"), with the presets served in `GET /api/host` `presets` (s 2 CPU/4 GiB, m 4/8, l 8/16, xl 16/32; `cli/crew:3869-3870`). The cost chip on a Train button MUST show the CPU and memory of the size the dialog will use, plus one seat. The resource bar MUST compare the cost against the host's room: memory against the scheduler budget (`/api/policy` `sched.memory`), CPU against `host.cpus` × `HOST_CPU_RATIO_PCT`, disk against the pool less `HOST_DISK_RESERVE`. The button is disabled, with the reason, when a cost does not fit. The prototype's flat `COST={cpu:2,mem:4}` (script line 29) MUST NOT be ported. Note that crew's own rule is that allotted is not used (`cmd_host`'s footnote, `cli/crew:3907`): the bar shows *allotted* against the budget, and says so.
- **Queue (missing).** The host runs one job at a time and refuses a second with `409 busy` (`jobs.py`; `fleet-floor/README.md`, "One job at a time on the host"). A training queue therefore needs a server-side **queue of pending `create` jobs**, not a client timer:
  - Proposed: `POST /api/world/train` enqueues `{fleet, role, agent, model, size, box, pool, actor, at}` into `<data dir>/world/train-queue.json` (one host-wide queue, FIFO, a fleet's items in order).
  - The front runs the head item as soon as the job slot is free: roster-set, then the plan, then the confirm, run as the enqueuing operator's confirmed intent. **The enqueue is the confirmation** (Q15 = A, decided 2026-12-05), because the dialog showed the plan's summary (box name, size, host room) before enqueueing.
  - If the plan at the head is **stale or fails** (for example the roster changed, the host room shrank, or the plan errored), the queue **stops**. Nothing behind it runs, and the world asks in Needs you (source `world`, kind `training`): **Retry** re-plans and continues, and **Remove** refunds the item and continues.
  - `GET /api/world/train` lists the queue with each item's phase (§5.3), and every tab and operator sees the same queue.
- **Reservation.** An enqueued item reserves its seat in the layout (`seats[fleet][box] = slot`, marked `reserved`) and its cost in the resource bar (shown hatched), so two operators cannot train into the same seat.
- **Refund (missing).** `DELETE /api/world/train/<id>` (or `POST …/cancel`) removes a **queued** item before its job starts. The seat and the reserved cost return (the refund), and nothing reaches crew. Once its job has started, cancel is refused with "the box is being created; discharge it when it is done". There is no partial refund: a started create runs to its end, and **Discharge** (`crew box rm`) removes the result. The prototype's instant refund at any point (`cancelTrain`, script line 2084) MUST NOT be ported.
- **Queue slot images.** Each slot shows the cached still of the **role's** droid (§0.2), with the role, the vendor as text, and the phase.

### 3.7 Health bar (#932)

#932 defines an HP-style bar under the member portrait: "silent is near zero, paused about 60%, asleep about 85%, idle or working near full, minus a little for each aborted session in the last day."

| Droid behaviour (§3.3) | Base HP |
|---|---|
| silent | 5% |
| held (paused, stopped, login needed) | 60% |
| asleep (including limited) | 85% |
| idle | 95% |
| working | 100% |
| working with `STUCK` | 50% |

- Subtract **5% per aborted session in the last 24 h**, floored at 5%. An aborted session is a `sessions[]` entry with `outcome` in (`TERMINAL`, `FAILED`, `killed`) or a non-zero `rc`, within 24 h (unit `sessions`, `units.py:690`; the store's one row per change, `/api/health`). The prototype's fixed `ABORTED` map (script line 107) is demo data.
- Signal: when `ping.ok == false` and the box is not yet wedged, subtract 10%.
- Colour: green ≥ 70%, amber 35% to 69%, red < 35%.
- The formula MUST be one function, shared by the portrait, the room cards and the map, and SHOULD be served by the collector as `hp` on each unit once two readers need it (the floor's #486 rule: one decision, made once).
- Next to the bar, the console shows the member's vitals as bars (`vitals`, #483), the 24 h strip from `GET /api/health?box=` (#899), and conditions (status effects: logins, integrity, model, pending resize, paused, stuck, limited, unreachable, as in #931's info plate).

---

## 4. Proposed collector API

All new routes live in the floor collector (`fleet-floor/server/floor/`), are host-level (answered by the front, like `/api/policy`, `server.py:policy_route` 110-160), sit behind the same auth (§8), and follow the floor's conventions: JSON in and out; `400` for a refused input with nothing written; `409` with `busy: true` for a claim or a moved etag; `500` with the result beside it when a write landed without its record; per-step `results[]`. Each MUST get its own module (for example `floor/world.py`), listed in `floor/__init__.py`'s map, and a row in the README route table.

### 4.1 `GET /api/world/state`: the aggregate snapshot

One request returns everything the world draws. Without it, the page would need 1 + N requests per poll (`/api/fleets`, then `/f/<id>/api/fleet` per fleet), and each would start a child floor (`front.py:Children.get`).

```json
{
  "live": true, "generated": "2026-12-05T10:00:00Z", "version": "0.1.4",
  "host": {"name": "dev-server-1"},
  "fleets": [
    {"id": "crew", "chair": "", "repos": ["heavy-duty/crew"], "schedule": "on",
     "url": "/f/crew/", "stale": false, "error": "",
     "units": [ { "...the unit record of /api/fleet, plus": "", "roles": ["builder"], "role": "builder", "fleet": "crew" } ]},
    {"id": "planner", "chair": "planner", "repos": ["heavy-duty/log"], "units": ["..."]}
  ],
  "job": {"current": null},
  "interval": 60, "ping_interval": 10
}
```

- The front MUST build it from its own fleet's `self.fleet.get()` and each child's `GET /api/fleet`, fetched concurrently over the existing proxy credentials (`front.py:proxy` 163-196), with a per-child timeout of 5 s. A child that does not answer contributes its last good snapshot with `stale: true` and `error`.
- It MUST NOT trigger probes. It reads the snapshots the pollers already hold. It MAY be cached for 2 s.
- **Children cost.** Today a child floor starts on first request to `/f/<id>/`. Serving the world starts one child per fleet (each a Python process with its own poller and pinger). This is acceptable at the expected fleet counts (4 to 10), but it is a resource change: the plan MUST measure it (doc 10, M1) and document it in the README.

### 4.2 `GET /api/world` and `PUT /api/world`: the layout document

The layout is owned by the server (§6). GET returns `{"world": {...}, "etag": "<sha256>"}`. PUT takes `{"world": {...}, "etag": "<the one read>"}`, validates the whole document (doc 06's `wCheck` rules: known types, finite coordinates within the terrain, build order, no overlap closer than 1 m), checks the etag (`409` with nothing written if moved), writes atomically (temp file, fsync, rename) with mode `0640` and the `crew` group, and appends a line to `<data dir>/world/.world-journal.log` (who, what changed). Mirror `roster_set`'s discipline (`roster.py:455`; etag `roster_etag`, 272).

### 4.3 Composite world actions

Each is a thin orchestrator over existing verbs. It holds the host's one-job slot (`jobs.py`) or the fleet claim (`actions.py` `FLEET_CLAIMED`, 298) for its duration, and answers per-step `results[]`, so a half-done action says which step failed.

| Route | Body | Steps (existing verbs) |
|---|---|---|
| `POST /api/world/rooms` | `{"repo":"owner/name","id"?,"at":{"x","z","rot"}}` | `create_fleet(id)` → `registry-set work [repo]` on the new child → layout insert. Refuses an existing id or repository. |
| `POST /api/world/train`; `GET /api/world/train`; `DELETE /api/world/train/<id>` | `{"fleet","role","agent","model"?,"size"?,"box"?,"pool"?}` | Validate (one of the 10 seats free, one triage, role is a droid role for the fleet, the cost fits), reserve the seat, enqueue (§3.6). At the head of the queue: roster-set append (etag) → `create` plan → `create` confirm → `pool-assign` if `pool` was given → seat marked occupied. DELETE refunds while the item is queued. |
| `POST /api/jobs` verb `chair-init` | `{"chair","agent","size","repo"?,"login"?}` | `crew <chair> init …` as a job, under the maintenance lock. |
| `POST /api/jobs` verb `up-all` / `down-all` | `{"plan":true}` / `{"confirm"}`, `include_chairs: true` (default; decided) | `crew --fleet <id> up` for each project fleet in one job, with one plan. |
| `POST /api/world/command` | `{"action":"start-all" or "stop-all" or "wake-silent","include_chairs":true,"force"?}` | The per-fleet action on each fleet in turn. Per-fleet results. |
| `POST /api/world/demolish` | `{"fleet","confirm":"<fleet id typed>"}` | For each member: `crew box rm <box>` (new; unhire, stop, delete the box and everything belonging to it) → `crew fleet rm <id>` (new; with `--chair` for a host building, refused out of reverse build order) → layout removal. Stops at the first failed step and reports. |
| `POST /api/world/discharge` | `{"fleet","box","confirm":"<box typed>"}` | `crew box rm <box>` → seat freed in the layout. |

### 4.4 `GET /api/world/activity?since=<cursor>`

A merged, newest-first feed of `{at, fleet, box?, source, text, level}` from: new `SESSION START`/`END` per unit (the logic of `liveTicker`, moved server-side), the jobs, roster and credentials journals (names and verdicts only, never a value), sentinel `opened`/`cleared`/`dismissed`, and remedy outcomes. It returns at most 200 entries plus `cursor`. Each text field is plain text. The page MUST render it with `textContent` (hostile log text is a tested case in the floor, `fleet-floor/README.md`, Tests).

### 4.5 Sustainment details

- `GET /api/sentinel` adds `cleared[]` (§3.4).
- `GET /api/sentinel/diagnoses` → `{"diagnoses":[{"finding","number","url","verdict","title","updated","excerpt"}]}`, through the engine App, cached 60 s, `?fresh=1`.
- `GET /api/mechanic/remedies` → `{"remedies":[{"number","url","action","box","lane"?,"until"?,"state","updated"}]}`; `state` is derived as in §3.4.
- `POST /api/queue/reject {source, ref, reason?}` (decided, Q7): semantics in §3.5. It is backed by the new CLI verb `crew queue reject <source> <ref> [--reason <text>]`, which goes through the engine App as `queue.py:approve` does. The verb sits beside a read-only `crew queue [--json]` that prints the same list as `GET /api/queue`. `crew queue` is host-level, so it joins the many-fleets allowlist in the dispatcher (`cli/crew:7830-7833`).
- Needs you gains one more source, **world**: a stopped training queue (§3.6). Its actions are Retry and Remove.

### 4.6 `GET /api/world/boards`

Per project-fleet repository: ready issues and open PRs, through the engine App, cached 5 min (like `/api/flow`, 15 min). Read-only.

### 4.7 Unit record additions (all fleets, `/api/fleet` too)

| Field | Type | Source |
|---|---|---|
| `role` | string or null | the member's one role, when it is a droid role for the fleet kind (§3.2), decided in `units.py`; `null` when `role_error` is set |
| `role_error` | string | `""`, `"multi-role"` (a legacy line with several roles, refused for new lines) or `"unknown-role"` |
| `roles` | string[] | the role column as written, for the report |
| `fleet` | string | the serving child's fleet id (needed once units from many fleets are merged) |

These are additive. Existing readers (`app.js`, the drill's floor-vs-CLI agreement) are unaffected.

---

## 5. Live updates

### 5.1 Cadences

The collector's own tiers are fixed by the floor: ping 10 s (`PING_INTERVAL_S`), evidence 60 s (`CREW_FLOOR_INTERVAL`, `server.py:699`), host tick 5 min. Polling faster than the source changes buys nothing.

| What | Endpoint | Cadence | Notes |
|---|---|---|---|
| Fleet state, every droid | `GET /api/world/state` | **15 s** (the floor's `POLL_MS = 15000`, `app.js:1619`) | The ping overlay is fresh within 10 s. |
| In-flight actions | `GET /f/<id>/api/actions` per fleet with an open card, or proposed `/api/world/actions` | 1 s while anything is in flight, else 5 s | As the floor (#766). |
| Jobs | `GET /api/jobs` | 1 s while a job runs or a training bar is visible, else 5 s | As the floor (`app.js:11226-11230`). |
| Needs you | `GET /api/queue` | 30 s, and right after any approve or dismiss | GitHub-backed. Its sources are cached server-side. |
| Activity | `GET /api/world/activity?since=` | 15 s, with the state poll | |
| Host bars | `GET /api/host` | 30 s (server cache 20 s) | |
| Scheduler and Policy (when open) | `GET /api/policy` | 60 s | The tick is 5 min. |
| Spend, Pressure (when open) | `/api/spend`, `/api/pressure` | 60 s (the floor's `loadSpend`, `app.js:10774`) | |
| Planner, diagnoses, remedies (when open) | `/api/planner`, proposed routes | 60 s | Cached 60 s server-side. |
| World layout | `GET /api/world` | on load, on focus, and every 60 s | etag compare. A changed etag (another tab or operator) reloads the layout without a page reload. |
| Fleets list | `GET /api/fleets` | 60 s (the floor's `loadFleets`) | Folded into `/api/world/state`. |

### 5.2 Rules

- Window-scoped polls (Scheduler, Spend…) MUST stop when the window closes, and all polls MUST pause while `document.hidden`.
- Two consecutive failed state polls → **STALE** (§3.3). `401` → "unauthorized — reload and sign in", the floor's wording (`app.js:1863`).
- Applying a snapshot MUST NOT stall the frame (doc 07). Diff the units by `box`, change only the droids whose behaviour changed, and never rebuild materials on a poll.
- A droid's behaviour change MUST animate (for example working → idle walks away from the bench). A poll MUST NOT teleport a droid, except on first load.

### 5.3 Training and construction progress

Crew reports no percentage. The training bar MUST be phase-based from the job record (`GET /api/jobs` `current`: verb, box, last printed line, elapsed): **queued** (0%, with its place in line), **roster saved** (10%), **planned** (20%), **creating** (20 to 75%, eased by elapsed time against the median of recent create jobs), **setting up and hiring** (75 to 99%), **trained** (100%, `hired == "yes"`; Q5 = A). The login is not a phase: a trained droid stands at its seat as LOGIN NEEDED until a human logs it in. A failed job turns the bar red with its last line. The bar MUST NOT reach 100% on a timer.

---

## 6. World persistence on a host

### 6.1 Ownership

| Option | Verdict |
|---|---|
| Browser `localStorage` (the prototype's `WKEY="fleetworld.v1"`, script line 1579) or the artifact DB (`wPlatform`, 1585) | MUST NOT be the source of truth in LIVE mode. The world is the host's, several operators share one floor (#923), and a second browser would see a different planet. The in-app demo host (§9) keeps its sandbox in memory, or under `localStorage` key `fleetworld.demo.v1`, and never touches the host's world. The artifact DB is a prototype artifact and MUST NOT be ported. |
| **Server-side file, owned by the crew service** | **Chosen.** `<data dir>/world/world.json`, where data dir is `floor/fleets.py:data_dir()` (`CREW_DATA_DIR`, default `/var/lib/crew`, #822), owned by the `crew` account, mode `0640`. Served by `GET/PUT /api/world` (§4.2). |

- The document is doc 06's schema (`version`, `seed`, `biome`, `buildings[]` `{type, fleet, x, z, rot, color, built_at}`), with `zone` renamed to `fleet`, plus `seats {<fleet>: {<box>: <slot or "desk">}}`. The prototype's `staff` (`wData`, 1582) MUST NOT be persisted: staffing is crew's truth, read live.
- Missing file → the server creates `{version:1, seed:<random 31-bit>, biome:<bootstrap biome>, buildings:[]}` on first GET, and the page offers the builder.
- A fleet, chair or member never depends on the layout. Deleting `world.json` loses only placement, colours and seats.
- `crew service teardown` keeps the data (README, Install), and so keeps the world. `--purge` removes it.
- **Every operator login may edit the layout** (Q13 = A, decided 2026-12-05). Every change is journalled in `.world-journal.log` with the actor, what changed (building placed, moved, rotated or removed; seat assigned or freed; colour) and the before and after etags.

### 6.2 Biome at server bootstrap (later feature)

- Doc 02's `BIOMES` table is the fixed set. Today it has one entry, `dust`.
- The admin picks the biome at bootstrap. Proposed: `sudo crew service setup --biome <id>` writes `WORLD_BIOME=<id>` to `/etc/crew/service.conf` (read with `fleets.service_conf_value()`, `floor/fleets.py:19`). The default is `dust`. An unknown id is refused with the list.
- On world creation the server copies `WORLD_BIOME` into `world.json.biome`. The page MUST treat `biome` as read-only: no picker, and PUT MUST refuse a changed `biome` (`400`). The admin changes it with a future `crew world biome <id>`, which keeps the seed and placements.
- An unknown biome in a stored document falls back to `dust` and says so in the HUD (data from a newer crew must not break an older page).

### 6.3 Seats

- A seat is assigned when training starts (§3.6) or, for a member first seen without one, by the page: the triage takes `desk`, and others take the lowest free slot. The page writes the seat back with `PUT /api/world`.
- A seat is freed on discharge. A member removed by hand from the roster loses its seat at the next layout write.
- Slot colours are fixed by index (the prototype's `SLOTS`, script line 30). A member keeps its colour for life.

---

## 7. Delivery: Fleet World is the new floor

**Decided 2026-12-05 (Q2 = B): Fleet World is the new floor.** It becomes the floor's main desktop page and replaces the Call (the god-view) and the Cell (the member console). The phone view stays as its own simple app, per #932. The retirement of the 2D desktop views is part of this project (doc 10, M10), not a later decision.

### 7.1 Options considered

| Option | For | Against | Verdict |
|---|---|---|---|
| A. A sibling page at `/world/`, with the Call and Cell kept | Lowest risk; the existing walks are untouched | Two desktop floors to keep in parity forever. #932 says "no Call page and no Cell page". | Rejected by the product owner (Q2). |
| **B. The world is the floor's desktop page at `/`, and the Call and Cell are retired** | One floor; the #932 direction; role droids everywhere; no vendor-art conflict | The Call's tested operations surface (tabs, actions, walks, drill reads) must reach parity in the world before it goes | **Decided.** It is delivered in two stages (§7.4). |
| C. A third level inside today's `fleet-floor/index.html` | One page | Puts three.js and ~5 MB of assets into the 1.1 MB canvas page that is being retired anyway | Rejected. |
| D. A separate top-level product with its own server | Isolation | A second server and auth; it duplicates the collector | Rejected. |

### 7.2 Layout in the repository

Fleet World lives under `fleet-floor/`, so it stays under the `scope:fleet-floor` label (`.github/labeler.yml:43-45`, `fleet-floor/**`), the `ci-floor` workflow and `fleet-floor/test/parts.map`, with no new scope row.

**During M2 to M9** (the world is built beside the old page):

```
fleet-floor/world/
  README.md            # what it is, how it is served, assets, licences
  build.sh             # sh, no deps: concatenates src/ into index.html; writes assets/manifest.json with sha256s
  index.html           # built, committed: page + inline CSS/JS + inline three.js; NO inline assets
  src/                 # style.css, body.html, *.js (split by doc 02..08 concern); demo.js (the in-app demo host)
  vendor/three/        # three.min.js, GLTFLoader.js, SkeletonUtils.js, meshopt_decoder.js — r146 pinned, MIT LICENSE, VERSION, SHA256SUMS
  assets/              # role-named models and textures (§7.3), manifest.json
  dev/                 # building gallery, droid clip gallery, QA and stress harness (not served)
```

**After M10** (the end state):

```
fleet-floor/
  index.html, build.sh, src/   # THE WORLD (moved up from fleet-floor/world/), served at /
  assets/, vendor/three/       # as above
  phone/                       # the phone app, extracted from today's src/app.js: index.html, build.sh, src/
  server/                      # the collector, unchanged in shape, plus the routes of §4
  test/                        # world walks; the phone walks; the Call/Cell walks removed or ported
  dev/                         # world galleries and QA; the old 2D asset map (whiteboard) removed
```

The spec folder `fleet-world/` (this branch) is documentation and reference. It is **not** under any `scope:*` row: `scope-coverage.yml` will flag it on the PR that lands it. That PR MUST either add `fleet-world/**` to `scope:docs` in `.github/labeler.yml`, or declare it in `.github/scope-coverage.allow` with a reason. M10 SHOULD remove `fleet-world/reference/` (13 MB) once the rebuild supersedes it.

### 7.3 three.js and the assets

fleet-floor's constraint is "self-contained, dependency-free … no build tools, no network, no external assets" (`fleet-floor/README.md:3-4`). The prototype loads three.js r146 from a CDN (four `<script src="https://cdn.jsdelivr.net/...">` tags) and fetches ~4.9 MB from `m/`. Both must change.

- **No network.** three.js MUST be vendored (`vendor/three/`, the exact r146 files the prototype uses, with `LICENSE` (MIT), `VERSION` and `SHA256SUMS`). `build.sh` MUST verify the checksums. A CDN URL anywhere in the built page MUST fail a test. Upgrading three.js is its own PR.
- **Dependency-free build.** `build.sh` stays POSIX sh plus `base64` and `sha256sum`: no npm and no bundler. Plain concatenation in a fixed order, as `fleet-floor/build.sh` does.
- **Assets: served, not inlined.** Inlining ~5 MB of glTF and WebP as base64 into a committed HTML would add ~6.6 MB, make every asset change a giant diff, and slow every test that reads the page. Instead:
  - The page is one committed `index.html` with CSS, JS and three.js inlined (~0.9 MB).
  - Assets are files under `assets/`, named by role (`builder.glb`, never `codex_*` or `c7_*`), each listed in `manifest.json` with its sha256 and size. The prototype's `ASSET` table (script line 4) is the model for the manifest.
  - The prototype stores glTF as JSON with a base64 `bin64` buffer (`glbFromJson0`, script line 260). The rebuild SHOULD store binary `.glb` (25% smaller, no decode step), keeping meshopt compression.
  - The collector serves the assets from an allowlist built from `manifest.json` at startup (no path traversal, no directory listing), with `Cache-Control: private, max-age=31536000, immutable`, the URL carrying the sha (`?v=<sha8>`), the correct `Content-Type` (`model/gltf-binary`, `image/webp`, `application/json`), and `X-Content-Type-Options: nosniff`.
- **Shipping (Q11 = A, decided 2026-12-05).** The assets ship **in the installer payload** with the rest of the tree (`dist/make-installer.sh` packs everything but `.git`, line 79). M2 records the payload size before and after.
- **No standalone demo build (Q12, decided 2026-12-05).** Only the app itself ships. There is no `--standalone` build, no committed or released single-file demo, and no `file://` mode. Opening `index.html` from disk shows a notice ("serve it with `crew floor`") instead of a broken loader. The demo lives **inside** the app as the start screen's **Load demo host** (§9). For development, any static server over the directory boots the app into its demo, because no collector answers.

### 7.4 How `crew floor` serves it, in two stages

`crew floor` (`cli/crew:cmd_floor`, 7549) is unchanged as a command. The routes change in two stages.

**Stage 1, preview (M2 to M9).** The world is served by the front at `/world/` and `/world/assets/<name>`, behind auth, next to the unchanged Call at `/`. The Call's command card and the lobby gain a **World (preview)** link. The world's member console reuses the Cell's tabs as they reach parity. Until a tab is ported, it MAY open the old tab in a new window. Under `/f/<id>/world/` the front redirects to `/world/`.

**Stage 2, the switch (M10).** It ships only when the parity checklist (§7.5) is green.

| Route | Before | After |
|---|---|---|
| `/` (desktop) | the Call of the home fleet | **the world** (host-wide) |
| `/` (phone, under ~700 px) | the Call's phone layout | the world's first script redirects to `/phone/` |
| `/phone/` | none | **the phone app**: fleets → members → member (vitals, Pause/Stop/Restart/Logs, Messages with the pinned composer), using the per-fleet APIs |
| `/f/<id>/` | that fleet's Call | redirect: desktop → `/#/b/<id>` (the world, that building open); phone → `/phone/#/f/<id>` |
| `/f/<id>/#/m/<box>`, `#/m/<box>/<tab>`, `#/member/<box>` (#870) | the Cell, a tab, Settings | redirect to `/#/m/<box>/<tab>` (the world's member console, same tab names) |
| `#/members`, `#/repositories`, `#/credentials`, `#/host`, `#/jobs` (#930) | Call tabs | redirect to the world's windows: Rooms, the building's Board, Vault, Host, Jobs |
| `/world/` | the preview | redirect to `/` |
| `/f/<id>/api/…`, `/api/…` | the APIs | **unchanged** |
| `/` with no fleets (#831 lobby) | `lobby.html` | the world in builder mode (only Planner HQ available). `lobby.html` is removed. |

The redirects are served by the front (a `302` for paths), plus a small hash-router shim in the world's first script for hash routes, so every bookmarked link from #870 and #930 still lands somewhere meaningful. A test MUST walk every old address.

Other rules:

- **WebGL unavailable** (no `WebGL2RenderingContext`, or context creation fails): the world MUST show a plain notice and link to `/phone/`, which works on a desktop as a simple list. It MUST NOT spin. (The old fallback, the Call, no longer exists after M10.)
- **Phones** (under ~700 px): the world is a landscape, desktop view (station standard). Phones go to `/phone/`. The phone app keeps the #930 phone scope and draws no 3D. It shows at most the role's cached still per member, never vendor art.

### 7.5 Parity checklist: what the world MUST carry before the switch

Everything the Call and the Cell do today MUST be reachable in the world, or be consciously dropped with the product owner's sign-off, before M10 flips `/`. This table is the checklist. Every row needs a walk that passes against the stub.

| Today (Call / Cell) | Endpoint | World home |
|---|---|---|
| Seat grid, map, state counters, status effects (silent, limited, disarmed, resize pending) | `/api/fleet` | home view, minimap, Rooms panel, building plates (§3) |
| Fleet switcher, **+ New fleet** | `/api/fleets` | buildings; **New room** (§3.6) |
| Board (quest log), Activity | unit `queue`, sessions | building Board window, Activity panel (§3.5) |
| Needs you, planner decision | `/api/queue`, `/api/planner` | Needs you panel and window (§3.5) |
| Tab **Crew** (`#/members`): member cards, Add member, roster editing (#764) with etag, model (#915), size (#922) | `/api/roster`, `roster-set` | building console: crew cards; member console Settings; Train (§3.6) |
| Tab **Repositories** (`#/repositories`): work and notify registries, overrides (#488), review panel (#879) | `/api/registries`, `/api/panel`, `registry-*`, `panel-set` | building console: Scope window (one work repository per fleet, Q1; notify list and overrides as today) |
| Tab **Vault** (`#/credentials`): credentials (#765), pool (#780), engine App (#864) | `/api/credentials`, `/api/pool`, `/api/engine` | Vault window (§3.5) |
| Tab **Host**: machine, boxes, Policy (#935), the queue (#936), Sentinel, Spend (#944), Pressure and Flow (#945 to #948) | `/api/host`, `/api/policy`, `/api/sentinel`, `/api/spend`, `/api/pressure`, `/api/flow` | Host bars; Scheduler, Policy, Spend, Sentinel windows; a **Pressure** window |
| Tab **Jobs** (#815): Up, Down, Create, Hire, Upgrade (incl. Hire on a disarmed member, #912), Resize plans | `/api/jobs` | Jobs window; Up and Down; member console Upgrade, Hire, Resize |
| Start all, Stop all, Wake silent | `/api/command` | Commands panel and room commands (§3.6) |
| Cell tabs Live, Health (#899), Size, Logins, Scope, Settings, Logs (transcripts), **Messages** (#930) | `/api/health`, `/api/logs`, `/api/command` | member console, same tab names and keys `1` to `7`, `M` for Messages |
| Cell actions Pause/Resume, Restart (graceful/force, #486), Stop/Start, Unhire, Logout, Force stop, Message | `/api/command` | member console; Discharge replaces Unhire-then-remove (§3.6); Unhire alone stays available |
| One action control (#900), in-flight claims (#766), job bar | `/api/actions`, `/api/jobs` | the same rules on every world control (§8) |
| STALE badge, DEMO badge, unauthorized | — | §5.2, §9 |
| Engine App manifest flow (#864) | `/api/engine/*`, `/engine/callback` | Vault window; the callback redirects back to `/` |
| Operator logins (#923) | Basic auth | unchanged |
| Phone view | the same `index.html` under 700 px | `/phone/` |
| `crew floor` prints the URL and password; `crew status` agreement in the drill | — | unchanged; the drill reads the world (doc 10 M9) |

Dropping any row requires an explicit product-owner decision, recorded in the M10 PR.

---

## 8. Security

### 8.1 Authentication

- Every new route, including the world page (`/world/` in stage 1, `/` after the switch), `/phone/` and the assets, MUST pass `Handler.authed()` (`server.py:67-93`): operator logins from `floor-operators` (scrypt, #923) when present, otherwise the shared `CREW_FLOOR_USER`/`CREW_FLOOR_PASS`. The failed-login throttle (five a minute per address) applies. No asset is public: the models are harmless, but an unauthenticated route widens the surface for nothing.
- `do_PUT` currently answers `405` after auth (`server.py:467-477`). `PUT /api/world` MUST be routed explicitly. Every other method on the new paths MUST answer `405` after auth, never before (the comment at `server.py:463-466`).
- Every mutation MUST carry `self.actor()` into its journal (`server.py:95-103`).
- The world's own child-floor calls go through `front.proxy`, which already forwards the actor in `X-Crew-Floor-Actor` (`front.py:166-167`).

### 8.2 Mutating actions

| Mutating | Endpoint |
|---|---|
| yes | `PUT /api/world` (layout only); `POST /api/world/rooms`, `/api/world/train` (and `DELETE …/train/<id>`), `/api/world/command`, `/api/world/demolish`, `/api/world/discharge`; `POST /api/jobs` (all verbs, including the new `chair-init`, `up-all`, `down-all`); `POST /f/<id>/api/command` (every action); `POST /api/policy`; `POST /api/planner/approve`; `POST /api/queue/approve`, `/dismiss`, `/reject` (and `crew queue reject`); `POST /api/fleets`; the engine routes |
| no | every `GET` listed in §3 and §4 |

Rules:

- **Confirmation tiers.** Layout-only edits (place, move, rotate, clear an orphan lot): no confirm, but undoable for 10 s. Member and room lifecycle (pause, restart, start, stop, wake, message): the floor's shared confirm dialog (#900), with force or graceful shown. Host-wide lifecycle (Start all, Stop all, Up, Down) and anything that runs a job: a plan first (`plan: true`), then confirm. **Destructive** (discharge, demolish, chair demolish): the operator MUST type the fleet or box name, and the dialog MUST list the steps (unhire and delete N boxes, delete the fleet), and state plainly that the boxes and their data are deleted.
- **CSRF.** The floor relies on HTTP Basic auth, which browsers attach automatically to same-origin requests, and `read_json_body` (`server.py:261-270`) does not check `Content-Type`. A cross-site `<form enctype="text/plain">` can therefore deliver a JSON-shaped body. Every new mutating route MUST require `Content-Type: application/json` and a custom header `X-Crew-Floor: 1` (which forces a CORS preflight that the floor never grants), and SHOULD reject a request whose `Sec-Fetch-Site` is `cross-site`. The world page sends both headers. This gap exists today on `/api/command`, `/api/jobs` and the rest. It MUST be raised as a separate Discussion, and MUST NOT be fixed silently inside a world PR.
- **No secrets.** The world never sends or displays a credential. Training's pool option sends only an entry name. A login value is entered only in the floor's Credentials panel.
- **Untrusted text.** Box names, notes, issue titles, log lines and finding text are attacker-influenced (a PR title reaches a caption). HTML MUST be set with `textContent` or escaped. Canvas textures (signs, labels) are safe by construction, but MUST cap length.
- **Headers.** Keep `X-Frame-Options: DENY` and `Referrer-Policy: no-referrer` (`server.py:300-301`), and add a CSP for the world and phone pages: `default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; connect-src 'self'; worker-src blob:`. No third-party origin is allowed, which the vendoring makes true.
- **The examples fallback.** Under the shipped `examples/` fallback the floor refuses to serve (#244). The world inherits that refusal and MUST NOT offer a builder over a definition nobody wrote.

---

## 9. Demo and LIVE modes

| Aspect | DEMO | LIVE |
|---|---|---|
| How it is chosen | The start screen's **Load demo host** (in LIVE, a sandboxed preview); or `?demo=1`; or served by a plain static server where no `/api/world/state` answers (development only). There is no `file://` mode and no standalone build (Q12). | Served by `crew floor` and `/api/world/state` answers `200` with `live: true` |
| Badge | `◈ DEMO DATA` | `◈ LIVE`, or `◈ STALE` after two missed polls |
| Data | `fleet-floor/world/src/demo.js`: a fixed dataset shaped **exactly** like `/api/world/state`, `/api/queue`, `/api/sentinel`, `/api/spend`… (ported from the prototype's `ZONES`, `SUST`, `ACCTS`, `LEAD`, but with crew's field names) | the collector |
| Simulation | Allowed and labelled: the sustainment loop (findings → diagnosis → remedy), state shuffles, the training timer | **None.** Every change comes from a poll |
| World layout | in memory, or `localStorage` key `fleetworld.demo.v1`; **Load demo host** and **Build your own** (the builder in the sandbox) | `GET/PUT /api/world`; **Arrange automatically** for unplaced fleets |
| Actions | Simulated locally, toasted "demo: nothing was sent" | Real, with confirm tiers (§8.2) |
| Start screen | Load demo host / Build your own | Skipped when the host's world has buildings. Otherwise, builder mode with "your host has N fleets not on the map". **Load demo host** is still offered, and opens the sandbox. |

- The demo dataset MUST pass the same schema validation as live answers. A test feeds the demo objects through the page's live `apply*` functions, so the two paths cannot drift. This is the floor's rule that the switch hides the mode from everything downstream (`app.js:1679`: "Server unit -> the record every panel already reads").
- A served page whose `/api/world/state` answers `401` MUST NOT fall back to DEMO. It says "unauthorized". A collector that answers with zero fleets is LIVE and empty, not DEMO (the floor's rule at `app.js:1750-1759`).
- In demo mode the role rule still holds: demo members carry `role` and `agent`, and droids are chosen by `role`.
- **The demo inside LIVE (Q12 kept the in-app demo).** In LIVE, **Load demo host** MUST open a sandbox that cannot reach crew:
  - every request goes to the in-page demo store, and `api()` refuses non-GET calls while the sandbox is open (asserted by a test);
  - the DEMO badge is shown, and the layout is never PUT;
  - **Leave demo** restores the live world and resumes polling.
  Without these guards, the in-app demo would conflict with LIVE, because the prototype's demo overwrote the saved world. The guards resolve that conflict, and they are a requirement, not an option.

---

## 10. Data-contract gap summary

| # | Gap | Proposal | Section |
|---|---|---|---|
| G1 | Role served as `room`; multi-role lines accepted; no droid-role verdict | **one role per member** enforced for project fleets (Q3); `role`, `role_error`, `roles`, `fleet` on every unit | 3.2, 4.7 |
| G2 | No host-wide aggregate | `GET /api/world/state` | 4.1 |
| G3 | No server-side world layout | `GET/PUT /api/world`, `<data dir>/world/world.json` | 4.2, 6 |
| G4 | Biome at bootstrap | `crew service setup --biome`, `WORLD_BIOME` in `service.conf` | 6.2 |
| G5 | Seats and slot colours | `world.json.seats` | 6.3 |
| G6 | Fleet removal | `crew fleet rm <id> [--chair]` (deletes the fleet; Q6, Q8), `POST /api/world/demolish` | 3.6, 4.3 |
| G7 | Chair init from the floor | job verb `chair-init` | 3.6, 4.3 |
| G8 | Host-wide Up/Down, Start/Stop all | job verbs `up-all`/`down-all`; `POST /api/world/command` | 3.6, 4.3 |
| G9 | Training as one action | `POST /api/world/train` | 3.6, 4.3 |
| G10 | Diagnoses | `GET /api/sentinel/diagnoses` | 3.4, 4.5 |
| G11 | Remedy history and state | `GET /api/mechanic/remedies` | 3.4, 4.5 |
| G12 | Cleared findings | `cleared[]` on `/api/sentinel` | 3.4 |
| G13 | Reject a proposal or remedy | `POST /api/queue/reject` plus `crew queue reject` (Q7) | 3.5, 4.5 |
| G14 | Host-wide activity feed | `GET /api/world/activity` | 3.5, 4.4 |
| G15 | Repository boards (ready, open PRs) | `GET /api/world/boards` | 3.5, 4.6 |
| G16 | Spend by role | `by_role` in `store.spend` | 3.5 |
| G17 | Planner plans and cross-repo lists | `plans[]`, `cross_repo[]` on `/api/planner` | 3.4 |
| G18 | Host name | `host.name` in `/api/world/state` | 3.1 |
| G19 | CSRF hardening (floor-wide) | JSON content type plus `X-Crew-Floor` header; a separate Discussion | 8.2 |
| G20 | `roles.md` says vendor colour | update the Embodiment column to role droids; the vendor units retire with the Call and Cell | 1 |
| G21 | One fleet = one repository (#932 blocker) | a project fleet's `repos.txt` holds exactly one work entry: refused by `registry-set` and `crew init --fleet --repo`, reported by `crew status` for existing fleets | 0.3, 3.1 |
| G22 | ~~Seat capacity 1 to 10 (#932)~~ | Not needed: seats are fixed at 10 (decided 2026-12-05) | 3.2 |
| G23 | Training queue and refund (#932) | `POST/GET /api/world/train`, cancel while queued; `train-queue.json` | 3.6 |
| G24 | Health as one served decision | `hp` on each unit (§3.7) | 3.7 |
| G25 | Box deletion | `crew box rm <box>` (unhire, stop, delete the box and everything belonging to it; Q6); `POST /api/world/discharge` | 3.6, 4.3 |
| G26 | The world as the floor | `/` serves the world; `/phone/` serves the extracted phone app; redirects for every old address; the parity checklist | 7.4, 7.5 |
| G27 | A stopped training queue needs a person | Needs you source `world` (Retry, Remove) | 3.6, 4.5 |

---

## 11. Questions for the product owner: all decided

The product owner answered Q1, Q4, Q6 and Q9, then every remaining question, on **2026-12-05**. Every row records a binding decision. The spec above is written to them. A later change goes through the product owner and this table.

| # | Question | Decision |
|---|---|---|
| Q1 | One fleet = one repository? | **Decided 2026-12-05: yes, one repository per fleet, enforced.** `registry-set kind=work` refuses a second entry. Existing multi-repository fleets are drawn closed with "needs one repository" until the operator splits them. There is no automatic migration. |
| Q2 | Should the world replace the Call and the Cell on the desktop (#932: "no Call page and no Cell page")? | **Decided 2026-12-05: B. Fleet World is the new floor.** It is the floor's main desktop page at `/`, and the 2D Call and Cell desktop views are retired within this project (doc 10, M10: parity checklist §7.5, redirects §7.4, dead code and tests removed, README and docs updated). The phone view stays as its own simple app (`/phone/`), per #932. |
| Q3 | A member with several roles? | **Decided 2026-12-05: B. One role per member.** Crew refuses a multi-role line in a project fleet. Existing multi-role lines are reported and drawn as a role-less placeholder with a warning until fixed. There is no droid-choice heuristic (§3.2). |
| Q4 | Seat capacity? | **Decided 2026-12-05: fixed at 10.** A fleet uses up to 10 members. It is not a field and cannot be changed. The world refuses training at 10, and longer rosters go to the overflow strip. |
| Q5 | When is training done? | **Decided 2026-12-05: A. When the box is created, set up and hired.** The droid then stands at its seat as LOGIN NEEDED until a human logs it in (§3.6, §5.3). |
| Q6 | Demolish: archive or delete the fleet? | **Decided 2026-12-05: delete it.** To bring it back, place the building again. Discharge **deletes each member's box and everything belonging to it**, through the new `crew box rm`. Demolish normally happens on an empty building, and discharge is the escape hatch for one that still has droids. |
| Q7 | Dismiss on planner and mechanic items? | **Decided 2026-12-05: B. Add a real reject verb:** `POST /api/queue/reject` and `crew queue reject`. Every Needs you item can be dismissed (§3.5, §4.5). |
| Q8 | May a host building be demolished? | **Decided 2026-12-05: A. Yes,** with the typed name, in reverse build order (Mechanic shop, then Sentinel watch, then Planner HQ). It deletes the chair droid's box and its fleet, the same as a crew building (§3.6). |
| Q9 | Host Stop all / Down: include the chairs? | **Decided 2026-12-05: yes,** they include the three chair droids. |
| Q10 | Should the old Call/Cell switch to role droids? | **Decided 2026-12-05: covered by Q2.** They are replaced by the world, so there is no separate update. The vendor-robot conflict is resolved by retirement. |
| Q11 | Where do the ~5 MB of assets ship? | **Decided 2026-12-05: A. In the installer payload.** |
| Q12 | A standalone demo HTML? | **Decided 2026-12-05: no standalone demo build.** Only the app ships. The in-app demo ("Load demo host" on the start screen) stays, as a sandbox that cannot reach crew while LIVE (§9). This resolves the one conflict found: the prototype's demo overwrote the saved world. |
| Q13 | Who may edit the layout? | **Decided 2026-12-05: A. Every operator login,** and every change is journalled (§6.1). |
| Q14 | A fleet on another host? | **Decided 2026-12-05: A. Not drawn.** Multi-host is a separate epic. |
| Q15 | Does enqueueing training count as confirmation? | **Decided 2026-12-05: A. Yes.** A stale or failed plan at the head of the queue stops the queue and asks in Needs you (§3.6). |
