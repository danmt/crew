# crew's floor API, v1 (#1046)

The routes under `/api/v1/` are the versioned contract between crew and the
clients that draw it (crew-world's CrewSource first). crew is the execution
side (#998, "Separation of concerns"): every route serves the real state crew
records, never a world concept; what a client draws from it is the client's.

Code: `floor/feed.py` (the event log, the streams, the collector, the routes)
and `floor/traffic.py` (a fleet's CI runs, pull requests and releases). Pinned
in-process by `fleet-floor/test/events.py`, read off a running front by
`fleet-floor/test/floor/world.sh`, whose answers are held to
`fleet-floor/test/fixtures/api-v1.json` (every key, the same type). The
day-one areas' declared routes and event families (#1085) have their own
samples, one file per area module, in `fleet-floor/test/fixtures/api-v1/`,
read by `fleet-floor/test/contract.py`.

The routes crew-world reads today (`GET /api/world/state`, `GET /api/sentinel`,
`GET /api/world/activity`, WORLD_API.md) are unchanged: v1 adds, it does not
replace.

## The door

- **Auth.** The floor's Basic login, as every route: no answer before it
  (`401`).
- **The front alone.** A fleet's child floor answers `/api/v1/…` with `404`.
- **Read-only today.** Every live v1 route is `GET`; any other method is
  `405`, an unknown path under `/api/v1/` is `404`. The areas' declared
  routes (below) add writable ones, each behind the guard it names, once
  its lane makes it live.
- **Not from another site.** A request with `Sec-Fetch-Site: cross-site` is
  `403`, as on the world's mutating routes, so a page the operator has open
  cannot spend the stream slots with the browser's cached login. The stream
  is also `403` for a `Sec-Fetch-Dest` other than `empty` (what
  `EventSource` and `fetch` send): it is never loaded as an image, a frame
  or a script. A client that sends no `Sec-Fetch-*` header (curl, a native
  app) passes.
- **The stream is asked for.** `GET /api/v1/events` is `406` unless its
  `Accept` names `text/event-stream`, which `EventSource` always sends and
  an `<img>`, a `<script>`, a frame or a form never does. Any other client
  must send `Accept: text/event-stream` itself: `curl -H 'Accept:
  text/event-stream'`, and a `fetch`-based reader must set that header too,
  since `fetch`'s default `Accept: */*` (and `application/json`) gets `406`.
  The other routes do not ask.
- **What is still open.** These hurdles hold off another site's page; they
  are not a same-site boundary. A page of the same site (another port of the
  floor's host, a sibling subdomain: `Sec-Fetch-Site: same-site`) can open
  the stream with `EventSource` and the browser's cached login, as can a page
  in a browser that sends no `Sec-Fetch-*` header (Safari before 16.4). Such
  a page reads nothing it could not read from the world's routes the same
  way, but it can hold stream slots (at most 16, each for at most an hour).
  Serve nothing else on the floor's host and port you do not trust.
- **Errors** are `{"ok": false, "error": "<one sentence>"}`.

## The event

Every event, whatever made it, has this shape:

```json
{"id": 1765700000123, "at": "2026-12-14T10:00:00Z", "kind": "unit",
 "fleet": "site", "box": "site-builder", "sev": "info",
 "subject": {"kind": "unit", "id": "site/site-builder"},
 "repeat": "unit:site/site-builder", "payload": {…}}
```

| field | value |
| --- | --- |
| `id` | an integer that only rises: the log's AUTOINCREMENT, which starts at the log's creation time in milliseconds. Stable across restarts; a log that was lost and made again starts above every id the old one gave. `null` on a heartbeat |
| `at` | when crew recorded it (ISO, UTC); for a source with its own time (a sentinel line, a store row, an activity line) that time |
| `kind` | `unit`, `queue`, `alert`, `job`, `activity`, `ask`, `bus`, `ci`, `reset` (the stream's, or the collector's in the log), and on the stream `heartbeat` |
| `fleet`, `box` | the fleet id and member box it is about, or `""` (host-wide) |
| `sev` | `critical`, `warning` or `info` |
| `subject` | `{kind, id}`: what it is about (below), or `null` |
| `repeat` | the key under which repeats of the same thing collapse (a client keeps the newest per key) |
| `payload` | the kind's own fields (below) |

### The kinds

Each is a change the front's collector saw in what crew already records,
compared with its last pass (kept in the log, so a restart compares with the
last pass, not with nothing). The first sight of a source records it and
says nothing: a client reads the state first, then the stream. A fleet
whose floor has not polled yet (it has just started: `generated` is null)
is no data, not a fleet whose members all left: it changes nothing until
its first poll. Each pass writes its events and its new baseline in one
transaction, so a write that fails loses neither: the next pass finds the
same change again.

| kind | source | subject | payload | sev |
| --- | --- | --- | --- | --- |
| `unit` | each fleet's `/api/fleet` units | `unit`, `<fleet>/<box>` | `op` (`added`, `changed`, `removed`), `changed` (the fields), `status`, `hired`, `behaviour`, `plate`, `role`, `session` (`"<kind> <key>"` of the running session, or `""`), `was` (the same fields before, or null) | `warning` for a STUCK, LIMITED, LOGIN NEEDED, SILENT, UNREACHABLE or WAITING ON A HUMAN plate |
| `queue` | Needs you (`GET /api/queue`) | `need`, `<source>:<ref>` | `op` `add` with the whole `item`, or `resolve` with `id` and `source` | a sentinel item's `critical`/`warn` as `critical`/`warning` |
| `alert` | the sentinel's log (`<state>/sentinel/log.jsonl`) | `finding`, its id (`<kind>:<subject>`) | `event` (`opened`, `cleared`, `dismissed`), `id`, `what`, `by`, `finding_kind`, `finding_subject`, `severity`, `needs_human`; a `cleared` carries the fleet, severity and subject the finding had while open. A log that was replaced is read again from its start, but only its lines stamped after the newest already read, or in that same second and not read then, are sent. Replaced means a new inode (a restore), a log that shrank, or one whose first 4 KiB are not what they were (a copy over it in place, a new file handed the old inode) | `opened`: the finding's `critical` or `warning`; else `info` |
| `job` | the host's one job slot (`floor-job.json`) | `job`, its id | `op` (`started`, `step`, `ended`), `id`, `fleet`, `verb`, `box`, `plan`, `argv`, `state`, `rc`, `started`, `ended`, `actor`, `step` | `warning` when it failed |
| `activity` | `GET /api/world/activity` (not its `session` lines: those are `unit` events) | its `source`, `""` | `source`, `text`, `level` | `warning` for a `bad` line |
| `reset` | the collector, when a source gave it more than it can read in one pass, so older lines may be missed: 200 activity lines or more (`GET /api/world/activity`'s most) of which the oldest is past the last pass's, or a line of its second not read yet (so a storm of 200 in one second is one reset, not one each pass), or a line written in that second after the last pass that the full answer leaves out (the second's line count grew); or a journal that grew more than the 64 KiB of its end that activity reads since the last pass (long lines: a config journal's `before=` and `after=`), whatever its lines' times, or one replaced by a file past 64 KiB whose kept lines start at or after the last pass's newest second | `null` | `reason` (which, and which journal), `source` (what lost track, e.g. `activity`) | `warning` |
| `ask` | a fleet store's event log (#984): an ask's message or its answer | `message`, `<box>:<msg id>` | `store_kind`, `type`, `verdict`, `reason`, `msg_id`, `seq` | `warning` when rejected |
| `bus` | the same log's every other row | as `ask` | as `ask` | as `ask` |
| `ci` | each fleet's traffic (below) | `run` (its id), `pr` (its number) or `release` (its id) | a run: the run record and `op: "run"`; a PR: the PR record and `op` (`opened`, `head`, `state`), or `op: "gone"` with `number`, `repo`, `head`, `state: "closed"` when it left the open list (closed or merged: the list does not say which); a release: the release record and `op: "release"` | `warning` for a run that ended not ok |

An open ask is also a Needs you item: its admission is a `queue` add, and its
message and answer are `ask` events.

### The engine's families (#1085; declared, not emitted yet)

The engine records each of its acts as a family row in its event log:
`kind` the family, `type` the op. On v1 such a row is an event of the kind
with the family's name, its `payload.op` the op. No family takes a kind
above (`job` is the host's job slot, so the job record's family is `work`).
Nothing emits these yet: a kind joins `version().kinds` when its lane emits
it. The list is `floor/contract/kinds.py`; each family's samples are in its
area's `fleet-floor/test/fixtures/api-v1/<area>.json`.

| kind | ops | subject |
| --- | --- | --- |
| `goal` | `added`, `edited`, `placed`, `closed` | `goal`, `<fleet>/g-<n>` |
| `board` | `created`, `edited`, `framed`, `ready`, `prioritized`, `ordered`, `split`, `parked`, `closed` | `item`, `<fleet>/i-<n>` |
| `lease` | `granted`, `refused`, `renewed`, `released`, `expired`, `pr-held` | `lease`, `<fleet>/l-<n>`; `refused` names the item |
| `work` | `opened`, `stage`, `plan-round`, `signoff`, `order-issued`, `order-done`, `pr-opened`, `ci`, `round-opened`, `round-closed`, `cap-hit`, `gate`, `merge-card`, `merged`, `cancelled` | `job`, `<fleet>/j-<n>` |
| `finding` | `candidate`, `routed`, `fixed`, `disputed`, `followup` | `finding`, `<fleet>/f-<n>` |
| `verdict` | `confirmed`, `refuted`, `unproven` | `finding` |
| `proposal` | `proposed`, `approved`, `rejected`, `withdrawn`, `applied` | `proposal`, `<fleet>/p-<n>` |
| `memory` | `written`, `stale`, `verified`, `compacted`, `archived` | `memory`, `<fleet>/m-<n>` |
| `escalation` | `opened`, `position`, `recommended`, `ruled`, `withdrawn` | `escalation`, `<fleet>/e-<n>` |
| `capacity` | `allotted`, `queued`, `started` | `fleet`, its id |
| `trail` | `posted`, `failed` | `job` |

## `GET /api/v1/events`: the push channel

Server-Sent Events (`text/event-stream; charset=utf-8`, `Cache-Control:
no-store`, `Connection: close`). Each event is one frame with no `event:`
name, so `EventSource.onmessage` receives every kind:

```
id: 1765700000123
data: {"id":1765700000123,"kind":"unit",…}

```

The stream opens with `retry: 3000`, then:

1. **A resume.** With `Last-Event-ID: <id>` (what `EventSource` sends on its
   own when it reconnects) or `?last_event_id=<id>` (a first connection that
   holds an id), every event after that id, in order.
   A **`reset`** instead, when the log cannot resume from that id: it is not a
   number, it is past the last id (another log), it is in the pruned range, or
   more than REPLAY_MAX events are behind it. A reset means *re-read the state
   (`/api/world/state`, …), then follow the stream*. It carries the last id as
   its `id`, so the stream continues from there:
   `{"id": <last>, "kind": "reset", "payload": {"reason", "asked", "last_id", "oldest_id"}}`.
   With no id, no replay: the stream starts at now (an event written while
   the stream opens is sent, never lost between the two).

   A `reset` can also be in the log itself (the kinds above): the
   collector's, with its own `id` and `payload.source`. It means the same:
   re-read the state, then follow the stream.
2. **A heartbeat** (below), then one every HEARTBEAT_S (5 s), with no `id:`
   line, so it never moves the client's Last-Event-ID.
3. **Every new event**, as it is recorded.

Query: `kinds=<kind>[,<kind>…]` sends only those kinds (an unknown kind is
`400`); `fleet=<id>[,<id>…]` only those fleets' events (and the host-wide
ones are not sent). `heartbeat` and `reset` are always sent.

### The bounds

| bound | default | knob | what happens |
| --- | --- | --- | --- |
| open streams | 16 | `CREW_EVENTS_MAX_STREAMS` | one more is `503` `{"ok": false, "error", "retry_after": 5}` with `Retry-After: 5` |
| a stream's buffer | 512 events | `CREW_EVENTS_BUFFER` | a client that far behind is dropped: the connection closes, and it resumes with its Last-Event-ID. A batch larger than the buffer is handed over a buffer at a time, each stream given 2 s to make room, so only a stream that does not drain is dropped |
| a blocked write | 15 s | `CREW_EVENTS_WRITE_TIMEOUT_S` | a client that stops reading is dropped the same way |
| a stream's life | 1 h | `CREW_EVENTS_MAX_AGE_S` | the connection closes, during a replay too; the client resumes |
| replay | 2000 events | `CREW_EVENTS_REPLAY_MAX` | more behind than that is a `reset` |
| retention | 24 h and 20000 events | `CREW_EVENTS_RETAIN_S`, `CREW_EVENTS_RETAIN_MAX` | older events are pruned; a resume from them is a `reset` |

Each stream holds one of the server's request threads, and only one; the
floor's server is threaded, so a held stream never waits on, or holds up,
another request. A stream ends when its client goes away (seen on the next
write, at most HEARTBEAT_S later), at a blocked write, at its age, or when
dropped; its thread and its place end with it.

The log is `<host state dir>/feed/events.sqlite` (`CREW_EVENTS_DB`
overrides). A state dir that cannot be written, or a log file that opens but
cannot be written (it is tried once at start), keeps it in memory: the
heartbeat says `persisted: false`, and a resume across a restart is then a
`reset`. A log another writer holds at start (the last front still
draining) is busy, not unwritable: it stays on disk, and each write waits
for it (`CREW_EVENTS_BUSY_S`, 10 s) and is tried again on the next pass.
Reads (the heartbeat, a new stream's last id, a replay) take a connection
of their own and never wait behind such a write.

The collector runs every `CREW_EVENTS_COLLECT_S` (5 s) while a stream is open
and every `CREW_EVENTS_IDLE_S` (30 s) otherwise; while no stream is open it
reads Needs you and the policy only as the world's state last read them, so
an idle host runs no extra CLI.

## `GET /api/v1/events/log?after=<id>`: the same, as one page

`{"api": "v1", "events": [<event>…], "reset": null | <reset event>,
"last_id", "oldest_id"}`, with the same resume rules, `kinds` and `fleet`.
With no `after`: no events, the ids alone. For a client that polls, and for
tests.

## `GET /api/v1/heartbeat`: the clock

The heartbeat the stream sends, as one answer:

```json
{"id": null, "at": "<iso>", "kind": "heartbeat", "fleet": "", "box": "", "sev": "info",
 "subject": null, "repeat": "heartbeat",
 "payload": {"now": 1765700000.123, "last_id": 1765700000123, "oldest_id": 1765699990001,
             "host": {"name": "<hostname>", "up": true, "uptime_s": 86400},
             "floor": {"uptime_s": 3600, "version": "0.1.4-rc33-dev"},
             "persisted": true, "streams": {"open": 1, "max": 16},
             "collector": {"at": "<iso of its last pass>", "error": ""}}}
```

`now` is the server's clock (epoch seconds); `last_id` the newest id the log
gave (the client's Last-Event-ID below it means it has events to read);
`oldest_id` the oldest it still holds (`null` when it holds none). A
`collector.at` that stops moving means the world is stale even though the
floor answers.

## `GET /api/v1/traffic[?fleet=<id>]`: each fleet's traffic

`{"api": "v1", "at": "<iso>", "fleets": [<traffic>…]}`, one per fleet (the
one asked for; an unknown fleet is `404`). Served from each fleet floor's
cache (`GET /api/traffic` on that floor), never a GitHub read per request.

```json
{"fleet": "site", "repo": "acme/site", "default_branch": "main", "source": "app", "error": "", "at": "<iso of the newest read>",
 "runs": [{"id": 101, "fleet": "site", "repo": "acme/site", "workflow": "ci", "path": ".github/workflows/ci.yml",
           "event": "pull_request", "actor": "octocat", "lane": "untrusted",
           "lane_why": "started by pull_request, which someone who cannot write to the repository can cause", "deploy": false, "pr": 7,
           "head_sha": "…", "head_branch": "feat", "attempt": 1, "state": "done", "status": "completed",
           "conclusion": "failure", "ok": false, "queued": "<iso>", "started": "<iso>", "ended": "<iso>", "url": "…"}],
 "prs": [{"number": 7, "fleet": "site", "repo": "acme/site", "head": "<sha>", "head_ref": "feat", "base": "main",
          "state": "open", "release": true, "opened": "<iso>", "updated": "<iso>", "url": "…"}],
 "releases": [{"id": 9, "fleet": "site", "repo": "acme/site", "tag": "v1.0.0", "draft": false, "prerelease": false,
               "created": "<iso>", "published": "<iso>", "url": "…"}],
 "deploys": [<the runs whose lane is deploy that ran or are on their way>],
 "reads": {"runs": {"at", "status", "error"}, "pulls": {…}, "releases": {…}},
 "budget": {"per_hour": 150, "used": 12, "held": 0}, "interval": 60}
```

- `default_branch`: the repository's, as the open pull requests' base
  repository last said it (`base.repo.default_branch`); with no open pull
  request, the last one seen, else `""` (not known). crew reads no
  repository object for it.
- `source`: `app` (read through the engine's App), `none` (no App on the host,
  or no FLEET_REPO: `error` says which), `off` (`CREW_TRAFFIC_S=0`), `unread`
  (the fleet's floor did not answer).
- A run: `state` is `queued` (GitHub's queued, waiting, requested, pending),
  `running` (in_progress) or `done` (completed), `status` GitHub's own; `ok`
  is `true` for a `success`, `neutral` or `skipped` conclusion, `false` for any
  other, `null` until done. `queued` is the run's creation, `started` its
  `run_started_at`, `ended` its last update once completed. `pr` is the run's
  own pull request, else the open pull request at its head, else `null`.
  `actor` is the login that started this attempt (GitHub's
  `triggering_actor`: a re-run's is who re-ran it, else `actor`), `""` when
  GitHub names none.
- A pull request in flight: an open one; `state` `open` or `draft`; `release`
  when it carries the `release` label.
- A run's `deploy` is `true` when it is a deploy workflow's (started by
  `deployment`, or a word of its workflow file's name or its name starts with
  `deploy`), whatever its lane: the lane is its trust, `deploy` its workflow.
  Always present; `false` for every other run. A `deployment_status` run is
  never a deploy, whatever its name: it watches one (e2e tests against a
  preview, a notice), it does not make one. That is the whole rule: crew does
  not read whether its sha is on the default branch.
- `deploys` are the runs whose lane is `deploy` (so `deploy` is `true` too)
  and that are queued, running, or done having run: never one that ended
  `skipped`, `cancelled`, `neutral`, `action_required`, `stale` or
  `startup_failure`. So a deploy workflow's push (to any branch or tag of the
  repository but Dependabot's), a dispatched, scheduled, released or
  merge-queue deploy, a `deployment` of a tag and one of the default branch
  at a commit the default branch's push runs show are there; a fork's run, a
  pull request's, a comment's, a `workflow_run`'s, a branch's `deployment` (a
  preview), a `deployment` of a commit not seen on the default branch and
  every other untrusted run never are. Releases are GitHub releases.

### The lane

crew's classification of a run's trust, from the run's own facts, the
default branch, its push runs seen and the releases' tags; first match wins. It is display
only: nothing gates on it. Trust is by the event that started the run alone,
against an allowlist: only `push`, `workflow_dispatch`,
`repository_dispatch`, `release`, `schedule`, `merge_group` and
`deployment` can be caused only by someone who can write to the repository. Every other event is `untrusted`, whoever
caused it, and crew reads nothing about who that was. The events an outsider
can cause are `issue_comment`, `issues`, `discussion`, `discussion_comment`,
`fork`, `watch`, `gollum`, `pull_request` (any action), `pull_request_target`,
`pull_request_review`, `pull_request_review_comment`, `check_run`,
`check_suite`, `status`, `workflow_run` and `deployment_status`; an event in neither list is `untrusted` too (fail
closed).

**A comment's ChatOps run and chained deploys are `untrusted` by design.** A comment's run
(a `/deploy` ChatOps command) looks the same whoever commented: GitHub runs
it on the default branch, and only its `triggering_actor` names who caused
it. A `workflow_run` run (a deploy chained after CI) carries the default
branch's head and the actor of the run before it, which a fork's pull request
or an outsider's comment can have started. Telling a maintainer from an
outsider would need GitHub's collaborator-permission read, which answers only
a caller with push access; the engine's App reads with a read-only token, so
the run cannot prove who triggered it. Such a run is `untrusted` and never in
`deploys`, but its `deploy` key still says it is a deploy workflow's: a
client shows it as "a deploy workflow, an untrusted trigger".

**A ChatOps relay that dispatches is trusted.** Sending a
`workflow_dispatch` or a `repository_dispatch` needs a token that can write
to the repository, so both are trusted alike, whoever's comment the relaying
workflow acted on: a relay (a `/deploy` comment workflow that dispatches the
deploy) inherits the relaying workflow's own permission check. A relay that
checks nothing makes an outsider's comment a trusted deploy; that is the
relay's to guard. The comment's own run stays `untrusted`.

| lane | when |
| --- | --- |
| `untrusted` | a fork's: its head lives in a fork, or a pull request into this repository that the run lists has a fork's head. GitHub lists on a run every open pull request whose head is the run's branch, in any repository: a fork's "sync upstream" pull request (head this repository, base the fork) is ignored. First, so a dynamic workflow on a fork's pull request is `untrusted` too |
| `untrusted` | started by an event that is not in the trusted list above (an outsider's, or one not known) |
| `hosted` | a GitHub-run dynamic workflow: its path is `dynamic/…` (Pages, CodeQL default setup, Dependabot), not a file of the repository, started by `dynamic` or a trusted event. Never in `deploys`, Pages' included |
| `untrusted` | started by `deployment` of a ref that is neither the default branch nor a tag (a `refs/tags/…` ref, or a published release's tag: a version-shaped name alone, `v2.0.0-preview`, may be a branch's): a branch's, possibly a pull request's preview, whatever that pull request's state (open, superseded, closed, merged); or the default branch not known (fail closed). An integration (a preview host, a bot) makes a deployment per pull request push, a fork's included |
| `untrusted` | started by `deployment` of the default branch at a commit not seen on the default branch: no `push` run of the default branch that the floor has seen on the runs page (since it started; the newest 500 commits are kept) has its `head_sha`. GitHub lists a deployment made with a commit SHA (a fork's pull request's preview) on the default branch, so only a push run, which only a writer can cause, proves the commit landed. A deployment of an older default-branch commit whose push run the floor never saw is `untrusted` too (fail closed) |
| `deploy` | a deploy workflow's run (`deploy: true`) started by `deployment` of a tag or of the default branch at a commit its push runs show, by `workflow_dispatch`, `repository_dispatch`, `release`, `schedule` or `merge_group`, or by a `push` to any branch or tag of the repository itself (a push needs write: `production`, `v1.2.3` and `prod-2026-12-15` alike), but not Dependabot's (its actor `dependabot[bot]`, or a `dependabot/…`, `dependabot-…` or `dependabot_…` branch). A `merge_group` deploy runs before its code lands on the default branch: the queue may still reject it |
| `release` | a run that is not a deploy workflow's, started by `release`, or a word of its file name or name starts with `release`, or its head branch is a version tag (`v1.2.3`, `1.2.3`) |
| `trusted` | anything else: a push, a schedule, a dispatch, a merge group; a deploy workflow's push by Dependabot (GitHub runs it without write) |

`lane_why` names the fact that decided. The runs list carries no runner
labels (one more read per run), so a runner is not a fact here.

### What it costs GitHub

Each fleet's floor reads its one repository (FLEET_REPO) through the engine's
App (the read-only board token, `engine.token_for`), every `CREW_TRAFFIC_S`
(60 s; `0` turns it off): one conditional GET each of the newest 30 runs and
the open pull requests (first: each carries the default branch), and the
newest 10 releases every fifth round. The repository itself is never read. Each carries the last answer's ETag,
so an unchanged list is a `304`, which costs no rate limit. Answers that are
not a `304` are counted: past `CREW_TRAFFIC_READS_PER_HOUR` (150) in the last
hour a list is not read until the hour frees room (`budget.held` counts the
reads held back), and the cache is served. No App, no read: a person's login
is never borrowed. Nothing else is read: never who caused a run.

## `GET /api/v1/version`

```json
{"api": "v1", "version": "0.1.4-rc33-dev", "floor": "floor@0.1.4-rc33-dev",
 "routes": ["/api/v1/events", "/api/v1/events/log", "/api/v1/heartbeat", "/api/v1/traffic", "/api/v1/version"],
 "kinds": ["unit", "queue", "alert", "job", "activity", "ask", "bus", "ci", "heartbeat", "reset"],
 "sevs": ["critical", "warning", "info"],
 "limits": {"streams": 16, "buffer": 512, "retain_s": 86400, "retain_max": 20000,
            "replay_max": 2000, "heartbeat_s": 5, "max_age_s": 3600}}
```

`api` moves only when a v1 field is dropped or changes meaning; fields and
kinds are added within v1, so a client ignores what it does not know.

## The areas' routes (#1085; declared, not live)

The day-one area modules (`floor/areas.py`'s `AREAS`) declare their routes
now, so every lane's path is fixed; each answers only once its lane makes it
live, and until then the path is `404` as above. Ids are the engine's
(`i-42`), qualified by fleet where the route is not (`site/i-42`).

- **Fleet scope** is `/api/v1/fleets/<fleet>/…`: answered by the front from
  the engine database, never by the fleet's child.
- **Writable.** A route that changes something is `POST`, `PUT` or `PATCH`
  (v1 was read-only before #1085) and takes the world's guard: a JSON body
  (`Content-Type: application/json`, at most 64 KiB), the floor's own
  `X-Crew-Floor: 1` header, and no `Sec-Fetch-Site: cross-site`; else `403`.
  The actor is the operator's login.
- **Operators only.** Goals, proposal decisions, rulings, strategy and
  capacity are set here or through the CLI; no role sends them on the bus.
- **Lists** are paged, at most 200 rows a page.

| route | area |
| --- | --- |
| `GET`, `POST /api/v1/goals`; `GET`, `PATCH /api/v1/goals/<id>`; `GET /api/v1/fleets/<fleet>/goals` (the goals placed in it) | goals |
| `GET`, `POST /api/v1/fleets/<fleet>/board`; `GET`, `PATCH …/board/<id>`; `POST …/board/<id>/order` | board |
| `GET /api/v1/fleets/<fleet>/leases` | leases |
| `GET /api/v1/fleets/<fleet>/jobs`; `GET …/jobs/<id>` (its rounds, findings and verdicts, paged) | jobrec |
| `GET`, `POST /api/v1/fleets/<fleet>/proposals`; `POST …/proposals/<id>/decide` | proposals |
| `GET /api/v1/fleets/<fleet>/memory` | memory |
| `GET /api/v1/fleets/<fleet>/escalations`; `POST …/escalations/<id>/rule` | rulings |
| `GET`, `PUT /api/v1/fleets/<fleet>/strategy` | strategies |
| `GET`, `PUT /api/v1/capacity` | dispatch |

## Not yet (#1046's other asks)

Alerts with stable history routes and a `seen` state (A3), Needs you ids and
`seen` (A2), a unit's `since` (A1), per-box usage now (A10), job plans and
output (A11) and serving the world's bundle (A18) are not in this version.
