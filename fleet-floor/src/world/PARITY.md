# Fleet World: the parity checklist (#932, doc 09 §7.5)

Everything the 2D Call and Cell did, and where the world carries it now that
`/` is the world. No row is dropped. "Walk" names the test that drives it
(`fleet-floor/test/`); "QA" is the visual review at 1600 × 1000 against the
stub host and the demo sandbox.

| ✓ | Today (Call / Cell) | Endpoint | In the world | Walk / QA |
|---|---|---|---|---|
| ✓ | Seat grid, map, state counters, status effects (silent, limited, disarmed, resize pending) | `/api/fleet` | home view and buildings (one droid per member at its seat, rings by state), the minimap (`#callmap`), the console's counters and condition chips, building labels; the overflow strip for members past ten seats | world.js; QA home, building |
| ✓ | Fleet switcher, **+ New fleet** | `/api/fleets` | the buildings (click, or `/?fleet=<id>`, `#/b/<id>`); the builder's **New room** | world.js; QA builder |
| ✓ | Board (quest log), Activity | unit `queue`, sessions | the building's dock: Board and Activity; the member's Quest log | browser walk; QA building |
| ✓ | Needs you, planner decision | `/api/queue`, `/api/planner` | Needs you in the dock with Approve / Reject / Dismiss, the planner's last decision | browser walk; QA building |
| ✓ | Tab **Crew** (`#/members`): cards, Add member, roster editing with etag, model, size | `/api/roster`, `roster-set` | a building's Crew window (key `1`), unchanged; at the host level every fleet's crew, each opening its building's Crew; the member console's Settings and Size | browser walk; QA crew tabs |
| ✓ | Tab **Repositories**: work and notify registries, overrides, review panel | `/api/registries`, `/api/panel`, `registry-*`, `panel-set` | a building's Repos window (key `2`); at the host level a list of fleets, each opening its own | browser walk |
| ✓ | Tab **Vault** (`#/credentials`): credentials, pool, engine App | `/api/credentials`, `/api/pool`, `/api/engine` | Vault window (key `3`), host-wide | browser walk |
| ✓ | Tab **Host**: machine, boxes, Policy, the queue, Sentinel, Spend, Pressure and Flow | `/api/host`, `/api/policy`, `/api/sentinel`, `/api/spend`, `/api/pressure`, `/api/flow` | the console's host bars; Host window (key `4`) with Pressure, Spend, Policy and the scheduler queue | browser walk; QA host tab |
| ✓ | Tab **Jobs**: Up, Down, Create, Hire, Upgrade, Resize plans | `/api/jobs` | Jobs window (key `5`); Up / Down in a building (that fleet) and at the host (`up-all` / `down-all`, plan then confirm); member console Create, Hire, Upgrade, Resize | browser walk; QA |
| ✓ | Start all, Stop all, Wake silent | `/api/command` | the command card: a building's fleet, or at the host every fleet and the chairs (`/api/world/command`) | browser walk, world.js |
| ✓ | Cell tabs Live, Health, Size, Logins, Scope, Settings, Logs, **Messages** | `/api/health`, `/api/logs`, `/api/command` | the member console (click a droid, `#/m/<box>/<tab>`), same names, keys `1`–`7`, `M` | browser walk; QA member |
| ✓ | Cell actions Pause/Resume, Restart, Stop/Start, Unhire, Logout, Force stop, Message | `/api/command` | the member console's command card; **Discharge** (`K`) beside them, Unhire stays | browser walk |
| ✓ | One action control, in-flight claims, job bar | `/api/actions`, `/api/jobs` | the same app.js rules on every control | browser walk |
| ✓ | STALE badge, DEMO badge, unauthorized | — | the console's badges; the world freezes its droids and says why when the collector stops answering; the demo is a sandbox with its own badge and Leave demo | stale walk, world.js |
| ✓ | Engine App manifest flow | `/api/engine/*`, `/engine/callback` | Vault window; the callback page links back to `/` | collector |
| ✓ | Operator logins | Basic auth | unchanged | collector |
| ✓ | Phone view | `index.html` under 700 px | `/phone/`: fleets → members → member; the world sends a phone there with the same fleet and member | phone walk; QA phone |
| ✓ | `crew floor` prints the URL and password | — | unchanged | cli |
| ✓ | Old addresses `/f/<id>/`, `#/members` …, `#/member/<box>`, `#/m/<box>/<tab>`, `/world/` | — | the front: `/f/<id>/` → `/?fleet=<id>` (hash kept), `/world/` → `/`; `route.js` opens the building, tab or member | collector (world.sh), browser walk; QA redirects |
