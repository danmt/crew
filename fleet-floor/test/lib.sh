# shellcheck shell=bash
# fleet-floor/test/lib.sh — what every part of run.sh shares (#1066): the
# reporters, the port band, the scratch dir and fixture fleet, the cleanup
# trap, the HTTP helpers, the main collector's boot, the browser's presence
# and the summary. Moved from run.sh verbatim. Sourced, never run, by
# test/parts/<part>.sh, which sets PART, HERE, FLOOR and BROWSER first: the
# `if [ "$PART" = ... ]` blocks below read PART exactly as they did in run.sh.
PART="${PART:?set by the part that sources lib.sh}"
HERE="${HERE:?set by the part that sources lib.sh}"
FLOOR="${FLOOR:?set by the part that sources lib.sh}"
BROWSER="${BROWSER:?set by the part that sources lib.sh}"
PART_START=$SECONDS

fmt_wall() { printf '%dm%02ds' $(($1 / 60)) $(($1 % 60)); }

PASS=0 SKIP=0
declare -a FAILS=()
ok()   { echo "ok   $1"; PASS=$((PASS + 1)); }
fail() { echo "FAIL $1${2:+  — $2}"; FAILS+=("$1"); }
skip() { echo "skip $1${2:+  — $2}"; SKIP=$((SKIP + 1)); }
# t NAME EXPECTED ACTUAL — the fixture-test idiom from shared/test/run.sh
t() { if [ "$2" = "$3" ]; then ok "$1"; else fail "$1" "expected [$2] got [$3]"; fi; }

command -v python3 >/dev/null || { echo "python3 required"; exit 1; }

# A busy port surfaced as a python traceback from deep inside socketserver,
# which reads like the collector is broken rather than like another copy of
# this suite is already running. Say so plainly, and name the way out.
port_busy() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null && { exec 3<&- 3>&-; return 0; }; return 1; }
# Every port this suite binds is its band, FLOOR_TEST_PORT+0 to +25, and every
# part uses the same band, because the parts of one run go one after another
# (CI gives each part a runner of its own). The collector part: the main
# collector at +0, store.sh's at +4, roster.sh's editor at +5, world.sh's
# front at +10. The page part:
# the main collector at +0. The page-live part: the collector-death one at +1,
# churn's at +2, #204's empty floor at +3, transition's at +6, stopped's at +9
# and workspaces.sh's at +7 and +8. The cli part: cli.sh's at +5..+25. A
# second run overlaps that band only from a base within 25 of this one, so
# +-25 is probed up front, by each part: a busy port discovered four minutes
# in reads as a broken collector, and a band shared with a live run reads as
# a collector answering the wrong suite (#767).
_base="${FLOOR_TEST_PORT:-8791}"
for _p in $(seq $((_base - 25)) $((_base + 25))); do
  if port_busy "$_p"; then
    echo "port $_p is already in use — another run of this suite is probably still going," >&2
    echo "  and this suite's ports are FLOOR_TEST_PORT+0..25, so a base within 25 of it meets it." >&2
    echo "  re-run with a different base:  FLOOR_TEST_PORT=$((_base + 200)) $HERE/run.sh --part $PART" >&2
    exit 1
  fi
done
unset _base _p   # no later file may build a port on them (#767 round 6)

TMP="$(mktemp -d)"
unset CREW_CONFIG_DIR CREW_EXPECT_OPERATOR_CONFIG DUTY_DIR
export XDG_CONFIG_HOME="$TMP/xdg-empty"
mkdir -p "$XDG_CONFIG_HOME"
PORT="${FLOOR_TEST_PORT:-8791}"
USER=operator
PASSWD="test-$$"

# Resolve the ping fixture knobs once. The collector and any suite that imports
# its effective production constants must describe the same running server.
FLOOR_TEST_PING_INTERVAL="${FLOOR_TEST_PING_INTERVAL:-2}"
FLOOR_TEST_PING_TIMEOUT="${FLOOR_TEST_PING_TIMEOUT:-4}"
FLOOR_TEST_PING_FAILS="${FLOOR_TEST_PING_FAILS:-2}"
# The staleness bound, DERIVED from the tier's resolved timeout (#626). The
# collector's default, PING_INTERVAL_S * (PING_FAILS_TO_WEDGE + 2), is safe
# only while the interval dominates the timeout, which production's 10 s / 5 s
# satisfies and this tier inverts: at 2 s / 4 s the default is 8 s while a
# round can take PING_TIMEOUT + 5 and a ping lives its own round plus one
# period, so `ff-wedged`'s served age reached 10–11 s and its wedge verdict
# flipped stale between a block's read and its POST. The worst case is
# 2 * (PING_TIMEOUT + 5) + 2 — the per-round bound twice, plus the sleep
# floor — so a changed timeout moves the bound with it. Exported, because
# every module suite that imports floor.ping must resolve the same number as
# the running collector; a suite that needs a SHORT bound sets it locally.
FLOOR_TEST_PING_STALE_AFTER="${FLOOR_TEST_PING_STALE_AFTER:-$(( 2 * (FLOOR_TEST_PING_TIMEOUT + 5) + 2 ))}"
export FLOOR_TEST_PING_INTERVAL FLOOR_TEST_PING_TIMEOUT FLOOR_TEST_PING_FAILS FLOOR_TEST_PING_STALE_AFTER
export CREW_FLOOR_PING_STALE_AFTER="$FLOOR_TEST_PING_STALE_AFTER"

export FLOOR_FIXTURE="$HERE/fixtures/fleet.txt"
# The fleet under the page is the fixture, so the walk may demand the states
# only the fixture guarantees: a hostile-log box, a first-session box, several
# offline. The drill deliberately does NOT set this -- a real fleet has no such
# boxes, and a healthy one has nothing offline, so those demands would fail on
# every host forever. cli.sh asserts both halves of that split.
export FLOOR_TEST_FIXTURE=1
export FLOOR_CALLS="$TMP/box-calls.log"
# The outbox bus (#984) keeps one long-lived `box exec` per member; the stub
# box is not a guest that can run its watcher, and the call log the suites
# count would carry a restart every few seconds. The bus has its own suite,
# shared/test/bus.sh, against a real watcher; the collectors here run without.
export CREW_BUS=0
export FLOOR_STATE="$TMP/state"
# The main collector's stub state under its own name: test/cli.sh, sourced
# later, re-exports FLOOR_STATE for its own stub and removes that directory,
# so a reader after it (browser.js resetting a fixture) names this one.
export FLOOR_MAIN_STATE="$FLOOR_STATE"
export PATH="$TMP/bin:$PATH"
mkdir -p "$TMP/bin" "$FLOOR_STATE"
ln -sf "$HERE/stub-box" "$TMP/bin/box"
: > "$FLOOR_CALLS"

# Keep ambient operator and duty configuration out of fixture resolution.
# These static assertions make removing either half fail in this suite. They
# read this file, not a part's state, so one part makes them: the collector.
if [ "$PART" = collector ]; then
  if grep -Fqx 'unset CREW_CONFIG_DIR CREW_EXPECT_OPERATOR_CONFIG DUTY_DIR' "$HERE/lib.sh"; then
    ok "suite unsets ambient crew and duty config"
  else
    fail "suite unsets ambient crew and duty config" "guard missing"
  fi
  # shellcheck disable=SC2016  # Match the literal assignment in this file.
  if grep -Fqx 'export XDG_CONFIG_HOME="$TMP/xdg-empty"' "$HERE/lib.sh"; then
    ok "suite pins empty XDG config"
  else
    fail "suite pins empty XDG config" "guard missing"
  fi
fi

# The fixture fleet is handed to the collector by env, NOT by swapping the
# tracked fleet.roster and restoring it on exit: any killed run then left the
# real roster clobbered in the working tree, one `git add -A` away from being
# committed.
export CREW_FLOOR_ROSTER="$HERE/fixtures/roster.txt"
export FLOOR_TEST_VERSION="crew 9.8.7-fixture ($FLOOR)"
# Exercise the same prerelease grammar used by candidate drills. The stub box
# emits this as its installed engine stamp; browser.js then has to carry the
# suffix all the way through the tile's integrity verdict.
export FLOOR_TEST_ENGINE_VERSION="9.9.9-rc1"

# ...and the suite's own operator fleet DEFINITION, which is a different thing
# (#244). `crew floor` and floor.py now refuse under the examples fallback,
# and CREW_FLOOR_ROSTER does not lift that: it selects a roster file while
# fleet.conf and the agent profiles still come from the resolved config dir.
# Exporting only the roster left every case here resolving that dir to the
# shipped examples/ — i.e. to the refusal. Built under $TMP, so it is the
# suite's own definition and not anything ambient: the unset above still keeps
# the operator's real config out, and this puts a known one in its place.
export CREW_CONFIG_DIR="$TMP/opconfig"
# The floor's operator logins (#923): a scratch file, absent until a case
# writes one, so every other case meets the shared login it always has.
export CREW_FLOOR_OPERATORS="$TMP/floor-operators"
# The host's data dir (#932): the world's layout lives in it, and the page is
# the world, so every collector here writes one. A scratch dir, never the
# real host's /var/lib/crew.
export CREW_DATA_DIR="$TMP/data"
mkdir -p "$CREW_DATA_DIR"
mkdir -p "$CREW_CONFIG_DIR"
cp "$HERE/fixtures/roster.txt" "$CREW_CONFIG_DIR/fleet.roster"
printf 'FLEET_HUMAN=fixture\n' >"$CREW_CONFIG_DIR/fleet.conf"
printf 'FLEET_REPO=heavy-duty/crew\n' >>"$CREW_CONFIG_DIR/fleet.conf"
# The alert sink is a host command from fleet.conf. `tee` is deliberately
# boring: it makes every delivered stdin message observable without a network
# service, credential, or box-side helper.
export FLOOR_ALERT_LOG="$TMP/reachability-alerts.log"
: >"$FLOOR_ALERT_LOG"
printf 'FLEET_FLOOR_ALERT_CHANNEL="tee -a %s"\n' "$FLOOR_ALERT_LOG" \
  >>"$CREW_CONFIG_DIR/fleet.conf"
# Every part builds this definition; the collector part asserts it, once.
if [ "$PART" = collector ]; then
  if [ -f "$CREW_CONFIG_DIR/fleet.roster" ] && [ "$CREW_CONFIG_DIR" = "$TMP/opconfig" ]; then
    ok "suite serves its own operator fleet definition, not the shipped examples"
  else
    fail "suite serves its own operator fleet definition, not the shipped examples" \
         "every floor.py in this suite would hit the #244 refusal"
  fi
fi

# shellcheck disable=SC2317  # invoked by the traps below, which shellcheck
# does not treat as a call site.
cleanup() {
  [ -n "${SRV:-}" ] && kill "$SRV" 2>/dev/null
  [ -n "${SRV2:-}" ] && kill "$SRV2" 2>/dev/null
  [ -n "${SRV3:-}" ] && kill "$SRV3" 2>/dev/null
  [ -n "${SRV4:-}" ] && kill "$SRV4" 2>/dev/null
  [ -n "${SRV5:-}" ] && kill "$SRV5" 2>/dev/null
  [ -n "${SRV6:-}" ] && kill "$SRV6" 2>/dev/null
  [ -n "${SRV7:-}" ] && kill "$SRV7" 2>/dev/null
  [ -n "${SRV8:-}" ] && kill "$SRV8" 2>/dev/null
  [ -n "${SRV9:-}" ] && kill "$SRV9" 2>/dev/null
  [ -n "${SRV10:-}" ] && kill "$SRV10" 2>/dev/null
  [ -n "${SRV11:-}" ] && kill "$SRV11" 2>/dev/null
  rm -rf "$TMP"
}
trap cleanup EXIT INT TERM

api() {  # api METHOD PATH [BODY] -> "<status>\n<body>"
  local m="$1" p="$2" b="${3:-}"
  if [ -n "$b" ]; then
    curl -s -u "$USER:$PASSWD" -X "$m" -H 'Content-Type: application/json' \
      -d "$b" -w '\n%{http_code}' "http://127.0.0.1:$PORT$p"
  else
    curl -s -u "$USER:$PASSWD" -X "$m" -w '\n%{http_code}' "http://127.0.0.1:$PORT$p"
  fi
}
status() { api "$@" | tail -1; }
body()   { api "$@" | sed '$d'; }
jqf()    { python3 -c "import json,sys;d=json.load(sys.stdin);print($1)" 2>/dev/null; }
unit()   { body GET /api/fleet | python3 -c "
import json,sys
d=json.load(sys.stdin)
u=[x for x in d['units'] if x['box']=='$1']
print(json.dumps(u[0]) if u else '{}')"; }
uf()     { unit "$1" | python3 -c "import json,sys;u=json.load(sys.stdin);print($2)" 2>/dev/null; }
# ufg BOX EXPR — like uf, with `g` bound to the snapshot's own `generated`
# epoch: a reading that is "on the host timeline" is on the timeline of the
# poll that produced it, not of whatever wall clock the assertion runs under
# (a slower poll — the store's full pull, a loaded runner — made the old
# `time.time()` comparison stale by the time units.sh reached it, #758).
ufg()    { body GET /api/fleet | python3 -c "
import json,sys,datetime
d=json.load(sys.stdin)
u=[x for x in d['units'] if x['box']=='$1'][0]
g=datetime.datetime.strptime(d['generated'],'%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc).timestamp()
print($2)" 2>/dev/null; }

# The main collector: the collector part asserts against it, and the page
# part walks it. Each part boots its own over its own stub state, so the walk
# stands on the fixture as written, not on what the control verbs left.
# boot_main_collector — the main collector: the collector part boots it after
# its Python suites, the page part before its ledger rows, as in run.sh.
boot_main_collector() {
if [ "$PART" = collector ] || [ "$PART" = page ]; then
  echo "== collector"
  CREW_FLOOR_PASS="$PASSWD" CREW_FLOOR_USER="$USER" CREW_FLOOR_PORT="$PORT" \
  CREW_FLOOR_BIND=127.0.0.1 CREW_FLOOR_INTERVAL=3600 \
  CREW_FLOOR_PROBE_TIMEOUT="${FLOOR_TEST_PROBE_TIMEOUT:-6}" \
      CREW_FLOOR_ACTION_TIMEOUT="${FLOOR_TEST_ACTION_TIMEOUT:-8}" \
  CREW_FLOOR_PING_INTERVAL="$FLOOR_TEST_PING_INTERVAL" \
  CREW_FLOOR_PING_TIMEOUT="$FLOOR_TEST_PING_TIMEOUT" \
  CREW_FLOOR_PING_FAILS="$FLOOR_TEST_PING_FAILS" \
  CREW_FLOOR_VERSION="$FLOOR_TEST_VERSION" \
    python3 "$FLOOR/server/floor.py" >"$TMP/server.log" 2>&1 &
  SRV=$!

  for _ in $(seq 1 60); do
    curl -fsS -u "$USER:$PASSWD" "http://127.0.0.1:$PORT/healthz" >/dev/null 2>&1 && break
    kill -0 "$SRV" 2>/dev/null || { echo "collector died:"; cat "$TMP/server.log"; exit 1; }
    sleep 0.5
  done
  # The first poll must finish before any fleet assertion, or every one of them
  # races the collector's startup and fails intermittently.
  for _ in $(seq 1 80); do
    [ "$(body GET /api/fleet | jqf "len(d['units'])")" != "0" ] && break
    sleep 0.5
  done
fi
}

# browser_ready — the page parts' browser: 0 when node, playwright-core and a
# browser are all here (PW_CHROME exported), else the skip or failure row.
browser_ready() {
  echo
  echo "== page${PART#page}"
  # Both halves must be present: the driver, and a browser for it to drive.
  # PW_CHROME lets CI point at the runner's preinstalled Chrome instead of
  # downloading one.
  CHROME_BIN="${PW_CHROME:-$HOME/.cache/ms-playwright/chromium-1234/chrome-linux64/chrome}"
  # On a developer machine a missing browser is a skip; in CI it is a failure.
  # Same words, different verdict: locally not everyone has Chrome, but a
  # skipped UI test on the merge gate reads exactly like a passing one.
  # CI sets FLOOR_TEST_REQUIRE_BROWSER=1.
  if [ "${FLOOR_TEST_REQUIRE_BROWSER:-0}" = "1" ]; then
    absent() { fail "browser walk" "$1 (FLOOR_TEST_REQUIRE_BROWSER=1: this is a failure, not a skip)"; }
  else
    absent() { skip "browser walk" "$1"; }
  fi
  if ! command -v node >/dev/null; then
    absent "node not installed"
  elif ! (cd "$HERE" && node -e "require('playwright-core')") >/dev/null 2>&1; then
    absent "playwright-core not installed (npm i playwright-core)"
  elif [ ! -x "$CHROME_BIN" ]; then
    absent "no browser at $CHROME_BIN (set PW_CHROME)"
  else
    export PW_CHROME="$CHROME_BIN"
    return 0
  fi
  return 1
}

# finish — the part's wall time and summary, and its exit status.
finish() {
echo
echo "== part $PART: wall $(fmt_wall $((SECONDS - PART_START)))"
echo "== summary: $PASS ok, $SKIP skipped, ${#FAILS[@]} failed"
if [ "${#FAILS[@]}" -gt 0 ]; then
  printf '  failed: %s\n' "${FAILS[@]}"
  exit 1
fi
exit 0
}
