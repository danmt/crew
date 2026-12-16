#!/usr/bin/env bash
# fleet-floor/test/parts/page-live.sh — run.sh's page-live part (#1066): workspaces.sh, then each walk on a collector of its own.
# Its own entry, so `shellcheck -x` on it follows only this part's files.
# Run it as `run.sh --part page-live`; run directly, it supervises its own reaping.
# Its body moved from run.sh verbatim, the `if [ "$PART" = ... ]` blocks too.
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
    *) echo "parts/page-live.sh: unknown argument: $1 (see run.sh --help)" >&2; exit 2 ;;
  esac
  shift
done
PART=page-live
# shellcheck source=lib.sh
source "$HERE/lib.sh"

export PORT USER PASSWD TMP
# ---- part: page-live (workspaces.sh, with or without a browser) -----------
# workspaces.sh boots its own collector over its own host (two fleets, a stub
# CLI) and reads nothing another collector writes. It drives the workspaces
# and lobby walks when a browser is here, and posts what they would without.
if [ "$PART" = page-live ]; then
  # shellcheck source=floor/workspaces.sh
  source "$HERE/floor/workspaces.sh"
fi

if [ "$BROWSER" -eq 1 ]; then
  if browser_ready; then
    # ---- part: page-live: each walk on a collector of its own ----------------
    if [ "$PART" = page-live ]; then
      # Killed collector, on its own throwaway instance (the page part's walk
      # keeps its own collector; this part has no other).
      echo
      echo "== collector death"
      SPORT=$((PORT + 1))
      CREW_FLOOR_PASS="$PASSWD" CREW_FLOOR_USER="$USER" CREW_FLOOR_PORT="$SPORT" \
      CREW_FLOOR_BIND=127.0.0.1 CREW_FLOOR_INTERVAL=3600 \
      CREW_FLOOR_PROBE_TIMEOUT="${FLOOR_TEST_PROBE_TIMEOUT:-6}" \
      CREW_FLOOR_ACTION_TIMEOUT="${FLOOR_TEST_ACTION_TIMEOUT:-8}" \
        python3 "$FLOOR/server/floor.py" >"$TMP/server2.log" 2>&1 &
      SRV2=$!
      # Wait for its FIRST POLL, not just the socket: a page that loads against a
      # collector with no snapshot yet sees an empty fleet, and the stale test
      # would then be asserting against a page that never went live.
      for _ in $(seq 1 120); do
        floor_snapshot="$(curl -fsS -u "$USER:$PASSWD" "http://127.0.0.1:$SPORT/api/fleet" 2>/dev/null)"
        grep -q '"box"' <<<"$floor_snapshot" && break
        sleep 0.5
      done
      if node "$HERE/stale.js" "http://127.0.0.1:$SPORT/" "$SRV2" "$USER" "$PASSWD"; then
        ok "page reports a dead collector"
      else
        fail "page reports a dead collector" "see output above"
      fi
      kill "$SRV2" 2>/dev/null

      # The roster changing under an open console. Its own collector, over its
      # own stub state: this one polls fast and owns a scratch roster the test is
      # allowed to edit.
      echo
      echo "== roster churn"
      CPORT=$((PORT + 2))
      cp "$HERE/fixtures/roster.txt" "$TMP/churn-roster.txt"
      mkdir -p "$TMP/state-churn"
      FLOOR_STATE="$TMP/state-churn" \
      CREW_FLOOR_ROSTER="$TMP/churn-roster.txt" \
      CREW_FLOOR_PASS="$PASSWD" CREW_FLOOR_USER="$USER" CREW_FLOOR_PORT="$CPORT" \
      CREW_FLOOR_BIND=127.0.0.1 CREW_FLOOR_INTERVAL=6 \
      CREW_FLOOR_PROBE_TIMEOUT="${FLOOR_TEST_PROBE_TIMEOUT:-6}" \
      CREW_FLOOR_ACTION_TIMEOUT="${FLOOR_TEST_ACTION_TIMEOUT:-8}" \
        python3 "$FLOOR/server/floor.py" >"$TMP/server3.log" 2>&1 &
      SRV3=$!
      for _ in $(seq 1 120); do
        floor_snapshot="$(curl -fsS -u "$USER:$PASSWD" "http://127.0.0.1:$CPORT/api/fleet" 2>/dev/null)"
        grep -q '"box"' <<<"$floor_snapshot" && break
        sleep 0.5
      done
      if SHOT_DIR="$TMP" node "$HERE/churn.js" "http://127.0.0.1:$CPORT/" \
           "$TMP/churn-roster.txt" "$USER" "$PASSWD"; then
        ok "roster churn"
      else
        fail "roster churn" "see output above"
      fi
      kill "$SRV3" 2>/dev/null

      # The read-only walk is NOT here. It used to be: a second full walk with
      # FLOOR_TEST_READONLY=1, watching the stub's call log to prove no control
      # command was issued. It cost ~3 minutes of a 10-minute CI to assert a
      # property about a fleet CI does not have, re-checking navigation, identity
      # and XSS that the walk above checked two minutes earlier.
      #
      # It moved to drill/rehearsal-app.sh, which has real boxes and wraps the
      # real `box` CLI to read the calls. CI tests the plumbing; the drill is what
      # gets to the metal. cli.sh asserts the drill still carries it, so this is a
      # move and not a deletion — a check that leaves CI and lands nowhere is the
      # same as a check that was deleted, and reads better in a commit message.

      # A box changing STATE under an open console: every other page test enters
      # a console and leaves within one poll, so the live-update path is
      # otherwise untested. A fast-polling collector of its own (#902), over its
      # own stub state and the fixture roster as written. It used to share
      # churn's, and so stood on churn's restored roster: churn.js removes the
      # roster's first box and restores the file in its teardown, and
      # transition.js walks the floor BY ROSTER INDEX, so a mid-restore snapshot
      # had it click one cell left of its target. The wait below is the same
      # wait: a snapshot with the working box in it before standing on it.
      TPORT=$((PORT + 6))
      mkdir -p "$TMP/state-transition"
      FLOOR_STATE="$TMP/state-transition" \
      CREW_FLOOR_PASS="$PASSWD" CREW_FLOOR_USER="$USER" CREW_FLOOR_PORT="$TPORT" \
      CREW_FLOOR_BIND=127.0.0.1 CREW_FLOOR_INTERVAL=6 \
      CREW_FLOOR_PROBE_TIMEOUT="${FLOOR_TEST_PROBE_TIMEOUT:-6}" \
      CREW_FLOOR_ACTION_TIMEOUT="${FLOOR_TEST_ACTION_TIMEOUT:-8}" \
        python3 "$FLOOR/server/floor.py" >"$TMP/server-transition.log" 2>&1 &
      SRV9=$!
      for _ in $(seq 1 120); do
        floor_snapshot="$(curl -fsS -u "$USER:$PASSWD" "http://127.0.0.1:$TPORT/api/fleet" 2>/dev/null)"
        grep -q '"ff-working"' <<<"$floor_snapshot" && break
        sleep 0.5
      done
      echo
      echo "== state transition"
      if SHOT_DIR="$TMP" node "$HERE/transition.js" "http://127.0.0.1:$TPORT/" "$USER" "$PASSWD"; then
        ok "state transition under an open console"
      else
        fail "state transition under an open console" "see output above"
      fi
      kill "$SRV9" 2>/dev/null

      # A fleet of only deliberately-stopped boxes (#203). It has to be its own
      # roster: the assertion is "the alarm counter reads zero", and the fixture
      # fleet is seventeen boxes broken in seventeen ways on purpose. Its own
      # collector over its own stub state (#902): it used to reuse churn's and
      # rewrite churn's roster, which made it the one walk that had to run last.
      #
      # ff-paused is paused by hand here, as it always was. It used to be needed:
      # `wake-silent` in the collector cases resumed it (test/floor/actions.sh)
      # in the state dir every collector shared. This part's stub state is its
      # own, so the line now restates what the fixture already says.
      echo
      echo "== a disarmed fleet raises no alarm (#203)"
      SPPORT=$((PORT + 9))
      mkdir -p "$TMP/state-stopped"
      echo paused > "$TMP/state-stopped/ff-paused.cron"
      printf 'ff-disarmed   grok    builder\nff-paused     codex   reviewer\n' \
        > "$TMP/stopped-roster.txt"
      FLOOR_STATE="$TMP/state-stopped" \
      CREW_FLOOR_ROSTER="$TMP/stopped-roster.txt" \
      CREW_FLOOR_PASS="$PASSWD" CREW_FLOOR_USER="$USER" CREW_FLOOR_PORT="$SPPORT" \
      CREW_FLOOR_BIND=127.0.0.1 CREW_FLOOR_INTERVAL=6 \
      CREW_FLOOR_PROBE_TIMEOUT="${FLOOR_TEST_PROBE_TIMEOUT:-6}" \
      CREW_FLOOR_ACTION_TIMEOUT="${FLOOR_TEST_ACTION_TIMEOUT:-8}" \
        python3 "$FLOOR/server/floor.py" >"$TMP/server-stopped.log" 2>&1 &
      SRV10=$!
      # Both halves, not just the count: the roster shrinking to two is one poll,
      # the re-pause landing in the snapshot can be the next one, and standing on
      # the first alone asserts against a box the collector still thinks is armed.
      for _ in $(seq 1 120); do
        if curl -fsS -u "$USER:$PASSWD" "http://127.0.0.1:$SPPORT/api/fleet" 2>/dev/null \
             | python3 -c "
import json,sys
u=json.load(sys.stdin)['units']
sys.exit(0 if len(u)==2 and all(x['disarmed'] for x in u) and any(x['paused'] for x in u) else 1)"; then
          break
        fi
        sleep 0.5
      done
      if node "$HERE/stopped.js" "http://127.0.0.1:$SPPORT/" "$USER" "$PASSWD"; then
        ok "a disarmed fleet raises no alarm"
      else
        fail "a disarmed fleet raises no alarm" "see output above"
      fi
      kill "$SRV10" 2>/dev/null

      # An all-unhired fleet, and the first box hired into it (#204). Its own
      # collector, because it is the one test here that owns BOTH halves of the
      # stub's input: a roster of two, and a private copy of the fleet fixture it
      # rewrites mid-run to hire a box. Reusing another collector would have
      # meant editing the fixture every other test in this suite reads.
      #
      # Fast interval: the acceptance criterion is that a console appears on the
      # NEXT POLL with no restart, so the poll is the thing being waited on.
      echo
      echo "== the empty floor, and the first box hired into it (#204)"
      HPORT=$((PORT + 3))
      printf 'hf-nothired   kimi    builder\nhf-absent     kimi    triage\n' \
        > "$TMP/hired-roster.txt"
      printf 'hf-nothired    running  nothired\nhf-absent      absent   working\n' \
        > "$TMP/hired-fixture.txt"
      mkdir -p "$TMP/state-hired"
      FLOOR_STATE="$TMP/state-hired" \
      FLOOR_FIXTURE="$TMP/hired-fixture.txt" \
      CREW_FLOOR_ROSTER="$TMP/hired-roster.txt" \
      CREW_FLOOR_PASS="$PASSWD" CREW_FLOOR_USER="$USER" CREW_FLOOR_PORT="$HPORT" \
      CREW_FLOOR_BIND=127.0.0.1 CREW_FLOOR_INTERVAL=4 \
      CREW_FLOOR_PROBE_TIMEOUT="${FLOOR_TEST_PROBE_TIMEOUT:-6}" \
      CREW_FLOOR_ACTION_TIMEOUT="${FLOOR_TEST_ACTION_TIMEOUT:-8}" \
        python3 "$FLOOR/server/floor.py" >"$TMP/server4.log" 2>&1 &
      SRV4=$!
      for _ in $(seq 1 120); do
        floor_snapshot="$(curl -fsS -u "$USER:$PASSWD" "http://127.0.0.1:$HPORT/api/fleet" 2>/dev/null)"
        grep -q '"hf-nothired"' <<<"$floor_snapshot" && break
        sleep 0.5
      done
      if SHOT_DIR="$TMP" node "$HERE/hired.js" "http://127.0.0.1:$HPORT/" \
           "$TMP/hired-fixture.txt" "$USER" "$PASSWD"; then
        ok "the empty floor, and the first box hired into it"
      else
        fail "the empty floor, and the first box hired into it" "see output above"
      fi
      kill "$SRV4" 2>/dev/null

      # Fleet World (#932): the world page on a collector of its own with a
      # fresh data dir (an empty layout), built the way an operator builds it,
      # then the navigation stress test (doc 07 §6) on its demo host. The
      # fixture freshness and the no-CDN rule are static and ride along.
      echo
      echo "== Fleet World (#932)"
      if (cd "$FLOOR/.." && node fleet-floor/test/world-fixture.js --check); then
        ok "world: the fixture is the demo's (world-fixture.js --check)"
      else
        fail "world: the fixture is the demo's (world-fixture.js --check)" "regenerate: node fleet-floor/test/world-fixture.js"
      fi
      if grep -Eq '<script[^>]+src="(https?:)?//|<link[^>]+href="(https?:)?//' "$FLOOR/index.html" "$FLOOR/phone/index.html"; then
        fail "world: no script or stylesheet from another origin" "index.html or phone/index.html names a remote URL"
      else
        ok "world: no script or stylesheet from another origin"
      fi
      WPORT=$((PORT + 12))
      mkdir -p "$TMP/world-data"
      CREW_DATA_DIR="$TMP/world-data" \
      CREW_FLOOR_PASS="$PASSWD" CREW_FLOOR_USER="$USER" CREW_FLOOR_PORT="$WPORT" \
      CREW_FLOOR_BIND=127.0.0.1 CREW_FLOOR_INTERVAL=3600 \
      CREW_FLOOR_PROBE_TIMEOUT="${FLOOR_TEST_PROBE_TIMEOUT:-6}" \
      CREW_FLOOR_ACTION_TIMEOUT="${FLOOR_TEST_ACTION_TIMEOUT:-8}" \
        python3 "$FLOOR/server/floor.py" >"$TMP/server-world.log" 2>&1 &
      SRVW=$!
      for _ in $(seq 1 120); do
        curl -fsS -u "$USER:$PASSWD" "http://127.0.0.1:$WPORT/api/world/state" 2>/dev/null | grep '"fleets"' >/dev/null && break
        sleep 0.5
      done
      if SHOT_DIR="$TMP" node "$HERE/world.js" "http://127.0.0.1:$WPORT/" "$USER" "$PASSWD"; then
        ok "world: build, open, select, and the sandbox sends nothing"
      else
        fail "world: build, open, select, and the sandbox sends nothing" "see output above"
      fi
      if node "$HERE/world-stress.js" "http://127.0.0.1:$WPORT/" "$USER" "$PASSWD"; then
        ok "world: navigation stress (0 bay steps, gap >= 1.00, few stalls)"
      else
        fail "world: navigation stress (0 bay steps, gap >= 1.00, few stalls)" "see output above"
      fi
      # The phone app (#932): every fleet, a fleet's members, a member's
      # console, and a desktop page on a phone landing there. Held to its
      # recorded count, as every walk is.
      PHONE_WALK_COUNT=6
      node "$HERE/phone.js" "http://127.0.0.1:$WPORT/" "$USER" "$PASSWD" 2>&1 | tee "$TMP/walk-phone.log"
      t "phone walk: green" 0 "${PIPESTATUS[0]}"
      t "phone walk: asserted its recorded count" "walk: $PHONE_WALK_COUNT ok, 0 failed" "$(tail -1 "$TMP/walk-phone.log")"
      kill "$SRVW" 2>/dev/null
    fi
  fi
fi

finish
