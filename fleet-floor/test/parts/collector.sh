#!/usr/bin/env bash
# fleet-floor/test/parts/collector.sh — run.sh's collector part (#1066): the Python suites, floor/*.sh (but workspaces.sh) and boxside.sh.
# Its own entry, so `shellcheck -x` on it follows only this part's files.
# Run it as `run.sh --part collector`; run directly, it supervises its own reaping.
# Its body moved from run.sh verbatim, the `if [ "$PART" = ... ]` blocks too.
# Its modules are sourced under `source=/dev/null` (#1066): followed through
# this entry they peaked at 3.3 GiB of ShellCheck, and each test/floor/*.sh and
# boxside.sh is linted on its own already (its `shell=bash` header, ci.yml's
# static job). lib.sh is still followed.
# shellcheck source-path=SCRIPTDIR/..
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FLOOR="$(dirname "$HERE")"
# Whatever this part starts dies with it (shared/test/reap.sh): run.sh
# --part already supervises the process this script runs in; run on its own,
# the part supervises itself.
if [ -z "${CREW_TEST_REAP_TOKEN:-}" ]; then
  # shellcheck source=shared/test/reap.sh
  source "$(dirname "$FLOOR")/shared/test/reap.sh"
  test_reap_supervise "$@"
fi

BROWSER=1
while [ $# -gt 0 ]; do
  case "$1" in
    --no-browser) BROWSER=0 ;;
    *) echo "parts/collector.sh: unknown argument: $1 (see run.sh --help)" >&2; exit 2 ;;
  esac
  shift
done
PART=collector
# shellcheck source=lib.sh
source "$HERE/lib.sh"

# ---- part: collector (the Python suites) ---------------------------------
if [ "$PART" = collector ]; then
  if python3 "$HERE/concurrent-actions.py"; then
    ok "fleet-wide actions run concurrently in stable order"
  else
    fail "fleet-wide actions run concurrently in stable order" "see output above"
  fi

  # #875: a member the host tick stopped is asleep, not a lost signal.
  if python3 "$HERE/asleep.py"; then
    ok "units: a stopped member the store saw hired is asleep; one the operator holds is held (#875, #898)"
  else
    fail "units: a stopped member the store saw hired is asleep; one the operator holds is held (#875, #898)" "see output above"
  fi

  # #898, #899: a member's intent, the verb each lifecycle action runs, the
  # state laid over a unit, a removal refused on duty, the health window.
  if python3 "$HERE/member-state.py"; then
    ok "member: intent, lifecycle verbs, held state and the health window (#898, #899)"
  else
    fail "member: intent, lifecycle verbs, held state and the health window (#898, #899)" "see output above"
  fi

  # #847: a job that reads finished has released its slot, so the next one starts.
  if python3 "$HERE/job-slot.py"; then
    ok "jobs: a job that reads finished has released its slot (#847)"
  else
    fail "jobs: a job that reads finished has released its slot (#847)" "see output above"
  fi

  # #922: the resize job — its arguments, its plan, and the lock it leaves.
  if python3 "$HERE/job-resize.py"; then
    ok "jobs: the resize job checks its arguments, runs only its plan, and leaves the lock to the CLI (#922)"
  else
    fail "jobs: the resize job checks its arguments, runs only its plan, and leaves the lock to the CLI (#922)" "see output above"
  fi

  # #879: the fleet's review panel — what the page reads and what a save writes.
  if python3 "$HERE/panel.py"; then
    ok "panel: the fleet's review panel is read, flagged and written in place (#879)"
  else
    fail "panel: the fleet's review panel is read, flagged and written in place (#879)" "see output above"
  fi

  # #932: the world's rules — the role, behaviour and health of a unit, the
  # layout's validation, seats at first sight, the page's allowlist.
  if python3 "$HERE/world-rules.py"; then
    ok "world: a unit's role, behaviour and health, the layout's rules, seats and the page's allowlist (#932)"
  else
    fail "world: a unit's role, behaviour and health, the layout's rules, seats and the page's allowlist (#932)" "see output above"
  fi

  # #1046: the push channel — the event log, the streams' bounds, the
  # collector's diffs, a fleet's traffic and its lanes, the /api/v1 routes.
  if python3 "$HERE/events.py"; then
    ok "events: the /api/v1 log, streams, bounds, diffs and traffic lanes (#1046)"
  else
    fail "events: the /api/v1 log, streams, bounds, diffs and traffic lanes (#1046)" "see output above"
  fi

  # #1085 (L0): the day-one contract — roles, bus types, event families, the
  # engine database's schema, the areas' routes, the review strategy — pinned
  # as shapes, with nothing acting on them.
  if python3 "$HERE/contract.py"; then
    ok "contract: the day-one shapes are pinned and nothing acts on them (#1085)"
  else
    fail "contract: the day-one shapes are pinned and nothing acts on them (#1085)" "see output above"
  fi

  # #864: the engine's GitHub App — tokens, the manifest flow, the floor's routes.
  if python3 "$HERE/engine.py"; then
    ok "engine: the host reads GitHub as its App, and no reply or journal holds the key (#864)"
  else
    fail "engine: the host reads GitHub as its App, and no reply or journal holds the key (#864)" "see output above"
  fi
fi

boot_main_collector

export PORT USER PASSWD TMP
# ---- part: collector (the module suites) ---------------------------------
if [ "$PART" = collector ]; then
  # One suite per collector module, at the path that mirrors it (#508 D2). They
  # share this collector and this file's reporters rather than each booting their
  # own: eight servers would cost CI eight first polls to assert what one does.
  #
  # The ORDER is load-bearing, and what it constrains is READS, not writes: a
  # suite belongs after whatever writes the stub state it reads. ping.sh is last
  # because the ping tier reads state the control verbs write; `wake-silent`
  # runs after the fixture's stopped box has been started, same rule, same
  # direction.
  #
  # "A suite that mutates stub state belongs at or after actions.sh" would be a
  # tidier rule and it is FALSE one file away: floor/server.sh's concurrency
  # block fires five real `pause` commands at ff-idle and is sourced before
  # actions.sh. That is fine, and why it is fine is the actual rule — `pause`
  # writes ff-idle.cron, the only assertions that read ff-idle read .state
  # (actions.sh's power verbs), and nothing downstream reads ff-idle's paused
  # flag at all. No read to order against, so no constraint. In cases.sh that
  # block ran AFTER those power verbs (line 379 against 247) and here it runs
  # before them; both trees green is the evidence that the distinction is real
  # and not a story.
  #
  # What this does NOT preserve is cases.sh's exact interleaving, and it cannot:
  # grouping by module is the whole of D2, and cases.sh ran each module's blocks
  # scattered through the file. Measured at the split on the --no-browser set,
  # branch against 394bdad, pivoting on the first actions.sh assertion
  # (`cmd: pause ok`) in each tree:
  #
  #   after -> before   51 names
  #   before -> after    0 names
  #
  # One direction, all of it. Nothing that ran before the control verbs now runs
  # after them, so no assertion reads state that is MORE mutated than it used to
  # be; the 51 read state that is less. They are `server.sh`'s HTTP/`logs:`/
  # concurrency rows, `fleet.sh`'s wedged-and-garbage rows, `units.sh`'s
  # snapshot-shape rows, and the `integrity:`/`ping:`/`creds:` rows that are
  # static greps or read fields the control verbs do not write. Both trees run
  # all of them green, which is the two-sided evidence: each asserts the same
  # value before the control verbs that it asserted after them.
  #
  # Re-measuring this needs one normalisation. `flow: a fresh tick is reported
  # as an age (N s)` puts a MEASURED duration in the assertion name, so two runs
  # of the same tree can differ by that one name; strip the parenthetical before
  # comparing the sets or it reports a difference that is a clock, not an order.
  #
  # So the invariant to keep when adding a suite is the read: place it after
  # whatever writes the state it reads, and if nothing it reads is written here,
  # position is free.
  # init.sh reads no stub state at all — it imports the package and asks what is
  # on it — so by the rule above its position is free. It goes first because it
  # is the package root, and because if the compatibility block is broken the
  # clearest possible report is the first suite saying so.
  # shellcheck source=/dev/null
  source "$HERE/floor/init.sh"
  # shellcheck source=/dev/null
  source "$HERE/floor/units.sh"
  # shellcheck source=/dev/null
  source "$HERE/floor/roster.sh"
  # shellcheck source=/dev/null
  source "$HERE/floor/fleet.sh"
  # store.sh reads no state another suite writes — its first half drives
  # store.py in-process over fixture records and its second boots a collector
  # of its own on PORT+4 over a private fixture — so by the rule above its
  # position is free; it sits with the collector suites it is about (#758).
  # shellcheck source=/dev/null
  source "$HERE/floor/store.sh"
  # shellcheck source=/dev/null
  source "$HERE/floor/server.sh"
  # shellcheck source=/dev/null
  source "$HERE/floor/actions.sh"
  # shellcheck source=/dev/null
  source "$HERE/floor/credentials.sh"
  # shellcheck source=/dev/null
  source "$HERE/floor/pages.sh"
  # shellcheck source=/dev/null
  source "$HERE/floor/pool.sh"
  # shellcheck source=/dev/null
  source "$HERE/floor/inflight.sh"
  # shellcheck source=/dev/null
  source "$HERE/floor/ping.sh"
  # Reachability transitions ride the ping tier and are asserted last, after the
  # earlier suites have left that tier running through many unchanged rounds.
  # That ordering is what makes alerts.sh's one-edge assertion a deduplication
  # test rather than a single-poll happy path.
  # shellcheck source=/dev/null
  source "$HERE/floor/alerts.sh"
  # registry.sh WRITES the fleet definition this whole file resolves against, so
  # by the read rule above it goes after every suite that reads it — and it puts
  # a `gh` stub on PATH, which boxside.sh below must not inherit. It restores
  # both before it returns; the position is the belt to that file's braces.
  # shellcheck source=/dev/null
  source "$HERE/floor/registry.sh"
  # world.sh boots its own front over its own host on PORT+10 (#932) and reads
  # nothing the shared collector's suites write, so its position is free.
  # shellcheck source=/dev/null
  source "$HERE/floor/world.sh"
  # workspaces.sh moved to the page-live part (#902): it boots its own
  # collector over its own host and drives the workspaces and lobby walks.
  # boxentry.sh reads the shared collector's snapshot and drives the module
  # in-process; it writes nothing the rest reads.
  # shellcheck source=/dev/null
  source "$HERE/floor/boxentry.sh"
  # The two scripts that normally only run inside a box, executed for real —
  # without this the collector assertions above are circular (they validate the
  # parser against stub-box's imitation of probe.sh, not against probe.sh).
  # shellcheck source=/dev/null
  source "$HERE/boxside.sh"
fi

finish
