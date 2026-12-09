#!/usr/bin/env bash
# shared/test/maintain.sh — the engine runs each driver=crew repository's
# pinned ceremony (#985), offline.
#
# The runner itself (fleet-floor/server/floor/maintain.py: the maintainer's
# App token, the pin, the cached checkout per tag, a pass and its cursor, the
# tick, an outbox ask, the bus's accept hook) is tested by
# fleet-floor/test/maintain.py against a stub GitHub and a stub
# ceremony-maintain; this suite runs it, then the tick's door to it
# (shared/lib/host/maintain.sh) with the runner stubbed.
# The grep literals below are source text, `$` and all.
# shellcheck disable=SC2016
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=shared/test/lib.sh
source "$HERE/lib.sh"
unset CREW_CONFIG_DIR CREW_EXPECT_OPERATOR_CONFIG
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
export XDG_CONFIG_HOME="$TMP/xdg-empty"

# --- the runner ------------------------------------------------------------------
if out="$(python3 "$ROOT/fleet-floor/test/maintain.py" 2>&1)"; then r=ok; else r=FAILED; printf '%s\n' "$out" | grep -v '^ok ' ; fi
t runner-suite ok "$r"
t runner-suite-ran-its-assertions 1 "$(grep -c '^maintain: passed [1-9][0-9]*, failed 0$' <<<"$out")"

# --- the tick's door ------------------------------------------------------------------
HOST_STATE_DIR="$TMP/state"
CREW_ROOT="$ROOT"
# shellcheck source=shared/lib/host/maintain.sh
source "$ROOT/shared/lib/host/maintain.sh"
CALLS="$TMP/calls"
REGISTRY=""
APP=1
# shellcheck disable=SC2086  # the fixture's registry is word-split on purpose
production_registry() { [ -z "$REGISTRY" ] || printf '%s\n' $REGISTRY; }
engine_configured() { [ "$APP" -eq 1 ]; }
maintain_py() { echo "$*" >>"$CALLS"; [ -z "${PY_FAIL:-}" ] || return 1; echo "  acme/site: maintain ..."; }

: >"$CALLS"; REGISTRY=""
t tick-no-repositories-runs-nothing "" "$(tick_maintain 0; cat "$CALLS")"
: >"$CALLS"; REGISTRY="acme/site acme/old"; APP=0
out="$(tick_maintain 0)"
t tick-no-app-is-said 1 "$(grep -c 'no GitHub App — no driver=crew repository is maintained' <<<"$out")"
t tick-no-app-runs-nothing "" "$(cat "$CALLS")"
: >"$CALLS"; APP=1
tick_maintain 0 >/dev/null
t tick-runs-every-fleet-repository "tick acme/site acme/old" "$(cat "$CALLS")"
: >"$CALLS"
tick_maintain 1 >/dev/null
t tick-dry-run-is-passed-on "tick --dry-run acme/site acme/old" "$(cat "$CALLS")"
: >"$CALLS"; PY_FAIL=1
tick_maintain 0 >/dev/null; rc=$?
t tick-a-failed-maintain-never-fails-the-tick 0 "$rc"
unset PY_FAIL

# --- wired into the host tick, before the board reads -----------------------------------
t tick-run-calls-maintain 1 "$(grep -c '^  tick_maintain "\$dry"$' "$ROOT/cli/crew")"
maint_line="$(grep -n '^  tick_maintain "\$dry"$' "$ROOT/cli/crew" | cut -d: -f1)"
read_line="$(grep -n '^  # 1. One read per repository, for the whole fleet.$' "$ROOT/cli/crew" | cut -d: -f1)"
t tick-maintains-before-it-reads yes "$([ -n "$maint_line" ] && [ -n "$read_line" ] && [ "$maint_line" -lt "$read_line" ] && echo yes || echo no)"
t crew-sources-the-door 1 "$(grep -c '^source "\$CREW_ROOT/shared/lib/host/maintain.sh"$' "$ROOT/cli/crew")"
t floor-hands-accepted-messages-to-the-runner 1 "$(grep -c 'bus.Bus(on_accept=\[maintain.asks().from_message\])' "$ROOT/fleet-floor/server/floor/server.py")"

suite_finish
