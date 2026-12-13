# shellcheck shell=bash
# shared/lib/host/mirror.sh — the host copy of each fleet's repository, and
# the read channel that feeds it to the members (#1024 PR 1).
#
# Sourced by cli/crew. Host-side only.
#
# THE SWITCH, per fleet and off by default: the fleet's fleet.conf
#
#     HOST_MIRROR=1
#
# Unset, nothing here runs and members read GitHub as they always have. Set:
#
#   - the HOST keeps one copy of each of the fleet's repositories, fetched
#     with the host's own credential (the engine's App, #864, or gh's own
#     login on a host with no App) — never a member's;
#   - every member box of the fleet holds a REPLICA of it, fed by the host
#     over the one door into a box (box_in), and its checkouts fetch from that
#     replica (shared/lib/common/checkout.sh) — a box reads no GitHub for git;
#   - the box's `gh` reads go to the engine instead (shared/bin/crew-gh.sh,
#     fleet-floor/server/floor/ghread.py). The box's own token stays until
#     #1024's third PR, but no read the shim maps to an operation uses it.
#
# WHERE: $HOST_STATE_DIR/mirrors/<fleet>/<owner>/<name>.git, a bare repo
# holding the upstream's branches, tags and pull request heads (MIRROR_REFSPECS).
# One directory per fleet, keyed by the fleet id, even when two fleets name
# one repository: the feeder for a fleet opens only its own directory, and
# only for a repository the fleet's own definition names (FLEET_REPO, #1014,
# else repos.txt). Nothing a box says chooses either.
#
# THE CHANNEL (a git daemon on the host bridge cannot be reached: box's host
# stack drops instance → host traffic). Two execs per feed, both host-run:
#   1. `crew-mirror-recv.sh --tips <repo>` — the replica's refs;
#   2. when they differ from the copy's: a list of every ref and a bundle
#      of only the objects the replica lacks, into `crew-mirror-recv.sh
#      <repo>`, which verifies, unbundles and sets the refs to that list.
# A box that has nothing yet is sent the copy's SEED first (a whole bundle,
# cached beside the copy and rebuilt daily), then the delta since the seed.
# Nothing flows back: the box's stdout is the only thing the host reads, and
# it only ever reads ref names and ids from it.
#
# WHEN: every wake (tick_restage, beside the fleet definition) and every host
# tick for every running member (mirror_pass); a copy older than
# MIRROR_FRESH_S is fetched before it feeds.
#
# A BOX IS NOT TRUSTED to answer well: every exec into it runs under a
# deadline (MIRROR_TIPS_S for its tips, MIRROR_EXEC_S for a delta, one scaled
# to the bundle for a seed), inside the box's budget for the tick
# (MIRROR_BOX_BUDGET_S), with no login shell, and the host reads at most MIRROR_TIPS_MAX bytes
# of what it prints (mirror_box_in), and of that only plain `<sha> <ref>`
# lines, at most MIRROR_TIPS_LINES, ever reach git (mirror_tips_clean); each
# git a feed runs has a deadline too. A box that refuses a delta for missing
# objects (3) is sent the cached seed, never a fresh whole bundle; so is one
# whose tips the copy knows none of, or whose delta would be more than
# MIRROR_DELTA_SEED_PCT of the seed — and no box is sent more than
# MIRROR_SEEDS_MAX seeds it took in 6 h. A feed that fails, or an exec that
# took more than half its deadline, waits (MIRROR_BACKOFF_S, doubling to an
# hour) before the next try, so no box makes the host bundle or send without
# end, nor holds the tick. `crew mirror feed --force <box>` lifts the cap and
# the wait; `box rm` and `hire` start a box's counts over. A box left unfed
# UNFED_TRIES (floor/mirror.py) feeds in a row is the sentinel's `mirror-unfed`, in
# Needs you (its checkouts wait; they never fall back to GitHub).
# BYTES ARE THE BUDGET (round 4): every byte the host sends a box — seeds and
# deltas, whatever the box answers — is counted in $m.bytes/<box>, and a box
# is sent no more than MIRROR_BYTES_X times the seed (at least
# MIRROR_BYTES_MIN) in MIRROR_BYTES_WINDOW_S. Past it the box is not fed: the
# reason is $m.overbudget/<box>, the sentinel's `mirror-unfed`, and `crew
# mirror feed --force <box>` starts its count over. A box that reports again
# the refs it had before the last feed it accepted ($m.sent/<box>) is failing,
# not fed again. A seed's send has a hard ceiling (MIRROR_SEED_CEIL_S) and is
# started only when that fits in the time the tick has left; a pass (or a
# wake) starts at most MIRROR_PASS_SEEDS_MAX seeds, counted when sent. A wake
# is a pass of one box with its own MIRROR_PASS_BUDGET_S, so the seeds one
# tick sends on wakes are bounded by (FLEET_MAX_RUNNING + 1) x
# MIRROR_SEED_CEIL_S of time (480 s each by default), on top of the pass.
# TIME IS THE BUDGET TOO (rounds 7, 8): every second of a box's OWN execs —
# its tips, its sends, its seed: the time inside mirror_box_in, never a
# lock's wait, a fetch or the host building the cached seed — is counted in
# <fleet>/boxes/<box>.time, and so is the host's work on what its tips chose
# (the delta, and its size against the seed's). A seed that lands is counted
# only past the second per MIRROR_SEED_RATE bytes it is owed: an honest box
# unpacking large repositories is not held back, a slow one pays the rest,
# and one that fails (refused, or stalled to its deadline) pays it all. A box
# is given MIRROR_BOX_TIME_S of it in MIRROR_TIME_WINDOW_S: an exec is cut to
# what is left (and running out of that is put off, not failed), and past it
# the box is not fed until the window frees. Over it in MIRROR_TIME_WINDOWS
# windows in a row is the sentinel's `mirror-unfed` (reason: time;
# <box>.overtime, gone with a turn that feeds every repository), and `crew
# mirror feed --force <box>` starts its count over. THE BOUND: a seed is
# never cut by it, so a window's time can pass MIRROR_BOX_TIME_S by one
# seed's MIRROR_SEED_CEIL_S (and the host's few ms on a delta), counted in
# full when it fails and past what it is owed when it lands; and a box
# that stays just under it costs that much an hour — about 600 s — and is
# never flagged. That is the accepted bound. Within a tick a box has
# MIRROR_BOX_BUDGET_S of its own execs: an exec given less than its own
# deadline because the box's earlier execs used the budget is cut, and one
# that runs out of it is put off; one that runs out of its own deadline is
# the box's failure. A seed put off after the box's own execs used half its
# budget is not put first in line. A box has one turn a tick, fed or not,
# within the tick's process (MIRROR_FED): a wake's turn is the pass's too.
# `tick --admit`, `--restage` and a bring-up are processes of their own and
# may give it another; the time ledger bounds those as it does every turn.
# A REFUSAL STANDS (round 8): a box past its seed cap or its byte budget is
# refused before the host builds anything for it (tips far behind the copy,
# or at its root, are a seed asked for), and the refusal ($m.refused/<box>)
# is not undone by a "current" answer — only a feed that lands, the window
# passing, or --force.
# A TICK IS NOT HELD by one fleet's copy (mirror_pass): its fetches start
# while the pass's MIRROR_PASS_BUDGET_S lasts, the stalest copy first, and
# then its feeds start while a budget of their own lasts, from where the last
# pass stopped (round robin: a box past the budget is first in line next
# tick); a pass sends at most MIRROR_PASS_SEEDS_MAX seeds, and a box whose
# seed waits for that is deferred (MIRROR_DEFER), never counted a failure.
# The copy is repacked daily, as its own step of the pass (mirror_gc); a feed
# holds its lock shared from reading the copy's refs through its last send,
# and a fetch waits for it. The copies of a fleet go with `fleet rm`, and
# when its switch goes off (mirror_pass).

MIRROR_REFSPECS=('+refs/heads/*:refs/heads/*' '+refs/tags/*:refs/tags/*' '+refs/pull/*/head:refs/pull/*/head')
MIRROR_FRESH_S="${CREW_MIRROR_FRESH_S:-60}"
MIRROR_SEED_MAX_S="${CREW_MIRROR_SEED_MAX_S:-86400}"
# The fetch's upstream. A suite points it at a local directory of bare repos.
MIRROR_GITHUB="${CREW_MIRROR_GITHUB:-https://github.com}"
MIRROR_EXEC_S="${CREW_MIRROR_EXEC_S:-300}"
# A delta's send: its own deadline, never past the box's budget for a tick
# (mirror_send), so that a send that runs out of it is the box's failure.
MIRROR_SEND_S="${CREW_MIRROR_SEND_S:-120}"
MIRROR_TIPS_MAX="${CREW_MIRROR_TIPS_MAX:-4194304}"
MIRROR_BACKOFF_S="${CREW_MIRROR_BACKOFF_S:-60}"
MIRROR_BACKOFF_MAX_S=3600
MIRROR_TIPS_LINES="${CREW_MIRROR_TIPS_LINES:-10000}"
MIRROR_SEEDS_MAX=2
MIRROR_SEEDS_WINDOW_S=21600
MIRROR_GC_S=86400
MIRROR_TIPS_S="${CREW_MIRROR_TIPS_S:-30}"
MIRROR_FETCH_S="${CREW_MIRROR_FETCH_S:-900}"
MIRROR_GC_EXEC_S="${CREW_MIRROR_GC_EXEC_S:-1800}"
# A seed's send: CREW_MIRROR_SEED_EXEC_S when set, else MIRROR_EXEC_S plus a
# second for every MIRROR_SEED_RATE bytes of it.
MIRROR_SEED_EXEC_S="${CREW_MIRROR_SEED_EXEC_S:-}"
MIRROR_SEED_RATE="${CREW_MIRROR_SEED_RATE:-1048576}"
MIRROR_DELTA_SEED_PCT=50
MIRROR_DELTA_SEED_MIN="${CREW_MIRROR_DELTA_SEED_MIN:-65536}"
MIRROR_BOX_BUDGET_S="${CREW_MIRROR_BOX_BUDGET_S:-180}"
MIRROR_PASS_BUDGET_S="${CREW_MIRROR_PASS_BUDGET_S:-600}"
MIRROR_PASS_SEEDS_MAX=1
MIRROR_SEED_CEIL_S="${CREW_MIRROR_SEED_CEIL_S:-480}"
MIRROR_BYTES_X=3
MIRROR_BYTES_MIN="${CREW_MIRROR_BYTES_MIN:-1048576}"
MIRROR_BYTES_WINDOW_S=86400
# The repack starts only with this much of the pass's budget left.
MIRROR_GC_MIN_S=60
# Seconds of its own execs a box may use in a window, and the windows in a
# row over it that are Needs you.
MIRROR_BOX_TIME_S="${CREW_MIRROR_BOX_TIME_S:-600}"
MIRROR_TIME_WINDOW_S=3600
MIRROR_TIME_WINDOWS=3
# A seed's free time: its bytes over this rate are what it is owed (the ms
# not counted, set by _mirror_seed_send for its send).
MIRROR_TIME_FREE_MS=0
# How long a feed waits for the copy a fetch or the repack holds.
MIRROR_LOCK_WAIT_S="${CREW_MIRROR_LOCK_WAIT_S:-300}"
# A feed put off to the next tick (a seed past the pass's quota): no wait, no
# unfed count.
MIRROR_DEFER=75
MIRROR_FORCE=0
# The seconds of the box's own execs this turn, a line each (a file:
# mirror_feed_member's), and whether this exec is held to the turn's budget
# (a seed's send is not: it has its own deadline).
MIRROR_TURN_FILE="" MIRROR_TURN_CAP=1
# How long a writer waits for a box's byte ledger.
MIRROR_LEDGER_WAIT_S="${CREW_MIRROR_LEDGER_WAIT_S:-30}"
# The pass's seed ledger (a file, a line a seed sent; set by mirror_pass, or
# by mirror_feed_member for a wake), and the pass's end (SECONDS).
MIRROR_PASS_SEEDS="" MIRROR_PASS_DEADLINE_AT=""
# A box's turn this tick, taken (fed or not): a wake's turn is the pass's.
declare -gA MIRROR_FED=()

mirror_conf() { # KEY — the last assignment wins, fleet.conf after the defaults
  { sed -n "s/^$1=//p" "$CREW_ROOT/shared/conf/fleet.defaults.conf" 2>/dev/null
    [ ! -f "$CONFIG_DIR/fleet.conf" ] || sed -n "s/^$1=//p" "$CONFIG_DIR/fleet.conf"
  } | tail -1 | tr -d "\"'\r"
}

mirror_enabled() { [ "$(mirror_conf HOST_MIRROR)" = 1 ]; }

mirror_repo_ok() { [[ "$1" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$ ]] && [[ "$1" != *..* ]]; }

# mirror_repos — the fleet's repositories: FLEET_REPO once #1014 sets it, the
# fleet's repos.txt until then. Only names of the OWNER/NAME shape.
mirror_repos() {
  local one r
  one="$(mirror_conf FLEET_REPO)"
  if [ -n "$one" ]; then
    mirror_repo_ok "$one" && printf '%s\n' "$one"
    return 0
  fi
  awk '{ sub(/^[[:space:]]+/, ""); sub(/[[:space:]]+$/, "") } $0 != "" && $0 !~ /^#/ { print $1 }' \
    "$CONFIG_DIR/repos.txt" 2>/dev/null | while IFS= read -r r; do
      mirror_repo_ok "$r" && printf '%s\n' "$r"
    done | awk '!seen[$0]++'
}

mirror_fleet() { # the fleet this definition is: one of the host's fleets, or FLEET_ID — never a guess
  local id dir
  if declare -F fleet_dirs >/dev/null; then
    while IFS=$'\t' read -r id dir; do
      [ "$dir" != "$CONFIG_DIR" ] || break
      id=""
    done < <(fleet_dirs 2>/dev/null)
  fi
  [ -n "${id:-}" ] || id="${FLEET_ID:-}"
  if [ "$id" = default ]; then
    echo "mirror: no host copy is kept for a fleet named 'default'; name the fleet" >&2
    return 1
  fi
  if [ -z "$id" ]; then
    echo "mirror: this configuration is none of the host's fleets; the host copy is kept per fleet (crew --fleet <id>)" >&2
    return 1
  fi
  printf '%s\n' "$id"
}

# mirror_path REPO — this fleet's copy of REPO; refused for a repository the
# fleet does not name, so no caller can open another fleet's.
mirror_path() {
  local repo="$1" fleet
  mirror_repo_ok "$repo" || { echo "mirror: '$repo' is not OWNER/NAME" >&2; return 2; }
  grep -qixF -- "$repo" <<<"$(mirror_repos)" \
    || { echo "mirror: $repo is not a repository of this fleet" >&2; return 2; }
  fleet="$(mirror_fleet)" || return 2
  [[ "$fleet" =~ ^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$ ]] || { echo "mirror: '$fleet' is not a fleet id" >&2; return 2; }
  printf '%s/mirrors/%s/%s.git\n' "$HOST_STATE_DIR" "$fleet" "$repo"
}

# mirror_git_auth REPO — sets MIRROR_AUTH (git -c words) and MIRROR_TOKEN
# (for the child's environment only) for fetching REPO as the host. The token
# reaches git through a credential helper that reads it from the environment:
# never argv, never the copy's config, never a file.
MIRROR_AUTH=() MIRROR_TOKEN=""
mirror_git_auth() {
  local owner="${1%%/*}"
  MIRROR_AUTH=(-c credential.helper=) MIRROR_TOKEN=""
  if declare -F engine_token >/dev/null; then
    engine_token "$owner" || { echo "mirror: ${ENGINE_LAST_ERROR:-the engine cannot read $owner}" >&2; return 1; }
    MIRROR_TOKEN="$ENGINE_TOKEN"
  fi
  if [ -z "$MIRROR_TOKEN" ] || [ "$MIRROR_TOKEN" = - ]; then
    # No App: the host's own gh login, as the engine's board reads use it.
    MIRROR_TOKEN=""
    MIRROR_AUTH+=(-c 'credential.helper=!gh auth git-credential')
  else
    # shellcheck disable=SC2016  # the helper expands it, in git's child
    MIRROR_AUTH+=(-c 'credential.helper=!f() { test "$1" = get || exit 0; echo username=x-access-token; echo "password=$CREW_MIRROR_TOKEN"; }; f')
  fi
}

# mirror_sync REPO — fetch this fleet's copy of REPO from upstream, as the
# host; made on first use. One fetch at a time per copy.
mirror_sync() {
  local repo="$1" m url head rc=0 at
  m="$(mirror_path "$repo")" || return 2
  url="$MIRROR_GITHUB/$repo.git"
  mkdir -p "$(dirname "$m")" || return 1
  (
    flock -w 300 9 || { echo "mirror: $repo: another fetch holds the copy" >&2; exit 1; }
    if [ ! -f "$m/HEAD" ]; then
      git init -q --bare "$m" || exit 1
      git -C "$m" config core.logAllRefUpdates false
    fi
    mirror_git_auth "$repo" || exit 1
    CREW_MIRROR_TOKEN="$MIRROR_TOKEN" GIT_TERMINAL_PROMPT=0 timeout -k 5 "$MIRROR_FETCH_S" \
      git -C "$m" "${MIRROR_AUTH[@]}" fetch --quiet --prune --no-auto-gc "$url" "${MIRROR_REFSPECS[@]}" \
      || { echo "mirror: $repo: the fetch from upstream failed" >&2; exit 1; }
    # The default branch, from upstream, when the copy's HEAD names nothing.
    if ! git -C "$m" rev-parse -q --verify HEAD >/dev/null; then
      head="$(CREW_MIRROR_TOKEN="$MIRROR_TOKEN" GIT_TERMINAL_PROMPT=0 timeout -k 5 "$MIRROR_TIPS_S" \
        git -C "$m" "${MIRROR_AUTH[@]}" ls-remote --symref "$url" HEAD 2>/dev/null | awk '$1 == "ref:" {print $2; exit}')"
      [ -z "$head" ] || git -C "$m" symbolic-ref HEAD "$head"
    fi
    date +%s >"$m.synced"
  ) 9>"$m.lock" || rc=$?
  return "$rc"
}

# mirror_gc REPO — each fetch leaves a pack; a day's worth go into one. Its
# own step of the pass, after the feeds, never in a feed's path; it takes
# the copy only when no fetch or feed holds it, and under a deadline.
mirror_gc_due() { # REPO — 0 when its copy is a day past its last repack
  local m at
  m="$(mirror_path "$1" 2>/dev/null)" || return 1
  [ -f "$m/HEAD" ] || return 1
  at="$(stat -c %Y "$m.gc" 2>/dev/null)"
  ! { [[ "$at" =~ ^[0-9]+$ ]] && [ $(( $(date +%s) - at )) -lt "$MIRROR_GC_S" ]; }
}

mirror_gc() {
  local m rc=0
  m="$(mirror_path "$1")" || return 2
  mirror_gc_due "$1" || return 0
  (
    flock -n 9 || { echo "mirror: $1: the copy is in use; repacked another tick"; exit 0; }
    timeout -k 5 "$MIRROR_GC_EXEC_S" git -C "$m" gc --quiet --prune=now 2>/dev/null \
      || { echo "mirror: $1: the repack did not finish within ${MIRROR_GC_EXEC_S}s" >&2; exit 1; }
    touch "$m.gc"
  ) 9>"$m.lock" || rc=$?
  return "$rc"
}

# mirror_fresh REPO — fetch unless the copy was fetched in the last MIRROR_FRESH_S.
mirror_fresh() {
  local m at
  m="$(mirror_path "$1")" || return 2
  at="$(cat "$m.synced" 2>/dev/null)"
  if [[ "$at" =~ ^[0-9]+$ ]] && [ $(( $(date +%s) - at )) -lt "$MIRROR_FRESH_S" ] && [ -f "$m/HEAD" ]; then return 0; fi
  mirror_sync "$1"
}

mirror_manifest() { # COPY — every ref the copy holds, `<sha> <ref>`, then `HEAD <ref>`
  git -C "$1" for-each-ref --format='%(objectname) %(refname)' refs/heads refs/tags refs/pull
  printf 'HEAD %s\n' "$(git -C "$1" symbolic-ref -q HEAD || echo -)"
}

# mirror_send BOX REPO REFLIST BUNDLE — one feed into BOX's replica. BUNDLE
# may be empty (refs moved onto objects the replica holds, or only deleted).
# rc 3 is the receiver's "objects missing".
# mirror_box_in BOX ARGS… — box_in under MIRROR_EXEC_S, its stdout cut at
# MIRROR_TIPS_MAX (past it: 1) and its stderr at 4 KiB. Cut short by the
# box's budget for this tick, an exec that runs out is put off (MIRROR_DEFER),
# not failed; slow is judged against its own full deadline.
mirror_box_in() {
  local out rc=0 LC_ALL=C s="$MIRROR_EXEC_S" cut=0 used t0 dt
  # Within the box's budget for this turn, counted in its own execs' time
  # (mirror_feed_member). What it would have had at the start of the turn is
  # its own deadline within that budget; only less than that — the box's
  # earlier execs this turn used the budget up — is cut, and running out of
  # it put off.
  # Nor past what is left of its time in the window (a seed's own deadline
  # is never cut by either: THE BOUND, above).
  if [ -n "$MIRROR_TURN_FILE" ] && [ "$MIRROR_TURN_CAP" = 1 ]; then
    [ "$s" -le "$MIRROR_BOX_BUDGET_S" ] || s="$MIRROR_BOX_BUDGET_S"
    used="$(_mirror_turn_used)"
    if [ $(( (MIRROR_BOX_BUDGET_S * 1000 - used) / 1000 )) -lt "$s" ]; then s=$(( (MIRROR_BOX_BUDGET_S * 1000 - used) / 1000 )); cut=1; fi
    used="$(_mirror_time_used_ms "$1")"
    if [ $(( (MIRROR_BOX_TIME_S * 1000 - used) / 1000 )) -lt "$s" ]; then s=$(( (MIRROR_BOX_TIME_S * 1000 - used) / 1000 )); cut=2; fi
    if [ "$s" -le 0 ]; then
      echo "mirror: $1: $(_mirror_cut_what "$cut") spent; the rest waits" >&2
      return "$MIRROR_DEFER"
    fi
  fi
  t0="${EPOCHREALTIME/./}"
  # The `.` keeps a last newline that $( ) would strip, so the size is the
  # bytes read. The box's client holds none of the host's lock fds.
  # shellcheck disable=SC2317 # box() is called by box_in
  out="$( (box() { timeout -k 5 "$s" box "$@" 5>&- 6>&- 7>&- 8>&- 9>&-; }; box_in "$@") 2> >(head -c 4096 >&2) \
          | head -c "$((MIRROR_TIPS_MAX + 1))"; r="${PIPESTATUS[0]}"; printf .; exit "$r")" || rc=$?
  out="${out%.}"
  # Its own time, in ms: the turn's, and the window's.
  dt=$(( (${EPOCHREALTIME/./} - t0) / 1000 ))
  [ -z "$MIRROR_TURN_FILE" ] || echo "$dt" >>"$MIRROR_TURN_FILE"
  # A seed's owed time only when it lands: one stalled to its deadline pays it all.
  if [ "$rc" -eq 0 ]; then _mirror_time_charge "$1" $((dt - MIRROR_TIME_FREE_MS)); else _mirror_time_charge "$1" "$dt"; fi
  [ "$dt" -le $((MIRROR_EXEC_S * 500)) ] || echo "mirror: $1: answered slowly ($((dt / 1000))s of its ${MIRROR_EXEC_S}s)" >&2
  if [ "${#out}" -gt "$MIRROR_TIPS_MAX" ]; then
    echo "mirror: $1 printed more than $MIRROR_TIPS_MAX bytes; not read" >&2
    return 1
  fi
  if [ "$rc" -eq 124 ] || [ "$rc" -eq 137 ]; then
    if [ "$cut" -ne 0 ]; then
      echo "mirror: $1: $(_mirror_cut_what "$cut") ran out; the rest waits" >&2
      return "$MIRROR_DEFER"
    fi
    echo "mirror: $1 did not answer within ${s}s" >&2
  fi
  [ -z "$out" ] || printf '%s' "$out"
  return "$rc"
}

_mirror_cut_what() { # CUT — what cut an exec short
  if [ "$1" -eq 2 ]; then echo "its ${MIRROR_BOX_TIME_S}s for the last $((MIRROR_TIME_WINDOW_S / 60)) min"; else echo "its ${MIRROR_BOX_BUDGET_S}s for this tick"; fi
}
_mirror_turn_used() { # ms of the box's own execs this turn
  awk '{ s += $1 } END { print s + 0 }' "$MIRROR_TURN_FILE" 2>/dev/null || echo 0
}

# THE TIME LEDGER: <fleet>/boxes/<box>.time, `<epoch> <ms>` an exec,
# under <box>.time.lock, written beside and renamed (_mirror_write).
_mirror_time_kept() { # FILE NOW — the ledger's lines inside the window
  awk -v now="$2" -v w="$MIRROR_TIME_WINDOW_S" '$1 ~ /^[0-9]+$/ && $2 ~ /^[0-9]+$/ && now - $1 < w' "$1" 2>/dev/null
}
_mirror_time_charge() { # BOX MS [TAG] — TAG `host`: the host's work its tips chose
  local d
  [ "$2" -gt 0 ] 2>/dev/null || return 0
  d="$(_mirror_box_dir)" && mkdir -p "$d" || return 0
  (
    flock -w "$MIRROR_LEDGER_WAIT_S" 5 || exit 0
    now="$(date +%s)"
    _mirror_write "$d/$1.time" "$(_mirror_time_kept "$d/$1.time" "$now")
$now $2${3:+ $3}"
  ) 5>"$d/$1.time.lock"
}
_mirror_time_used_ms() { # BOX — ms inside the window
  local d
  d="$(_mirror_box_dir)" || { echo 0; return; }
  _mirror_time_kept "$d/$1.time" "$(date +%s)" | awk '{ s += $2 } END { print s + 0 }'
}
mirror_time_used() { # BOX — seconds of its own execs inside the window
  echo $(( $(_mirror_time_used_ms "$1") / 1000 ))
}

# _mirror_time_over BOX — 0, said, when BOX has used its time in the window;
# each window it is over in is counted in <box>.overtime (`<windows in a
# row> <since> <window>`), which the sentinel reads (floor/mirror.py).
_mirror_time_over() {
  local box="$1" d used n=0 since w last
  # Over: not a whole second left of it, what an exec is cut to (mirror_box_in).
  used="$(_mirror_time_used_ms "$box")"
  [ $((MIRROR_BOX_TIME_S * 1000 - used)) -lt 1000 ] || return 1
  used=$(( (used + 999) / 1000 ))
  echo "mirror: $box: its execs took ${used}s of the last $((MIRROR_TIME_WINDOW_S / 60)) min, all it may use ($MIRROR_BOX_TIME_S); fed when that frees (crew mirror feed --force $box)" >&2
  d="$(_mirror_box_dir)" || return 0
  w=$(( $(date +%s) / MIRROR_TIME_WINDOW_S ))
  read -r n since last 2>/dev/null <"$d/$box.overtime" || true
  if ! [[ "${n:-}" =~ ^[0-9]+$ && "${since:-}" =~ ^[0-9]+$ && "${last:-}" =~ ^[0-9]+$ ]]; then n=0 last=-2; fi
  if [ "$last" -ne "$w" ]; then
    if [ "$last" -eq $((w - 1)) ]; then n=$((n + 1)); else n=1 since="$(date +%s)"; fi
    _mirror_write "$d/$box.overtime" "$n $since $w"
  fi
  [ "$n" -lt "$MIRROR_TIME_WINDOWS" ] || echo "mirror: $box: over its time $n windows in a row; Needs you" >&2
  return 0
}

mirror_send() {
  local box="$1" repo="$2" reflist="$3" bundle="$4" refs head bytes=0 m s
  m="$(mirror_path "$repo")" || return 2
  # A seed's own deadline (MIRROR_SEND_DEADLINE), else a delta's:
  # MIRROR_SEND_S, within MIRROR_EXEC_S and the box's budget for a tick.
  s="${MIRROR_SEND_DEADLINE:-}"
  if [ -z "$s" ]; then
    s="$MIRROR_SEND_S"
    [ "$s" -le "$MIRROR_EXEC_S" ] || s="$MIRROR_EXEC_S"
    [ "$s" -le "$MIRROR_BOX_BUDGET_S" ] || s="$MIRROR_BOX_BUDGET_S"
  fi
  refs="$(awk 'NF == 2 && $1 != "HEAD"' <<<"$reflist")"
  head="$(awk '$1 == "HEAD" {print $2}' <<<"$reflist")"
  [ -z "$bundle" ] || bytes="$(stat -c %s "$bundle")"
  # Counted before it goes, whatever the box answers.
  [ "${MIRROR_BYTES_TAKEN:-0}" = 1 ] || _mirror_bytes_take "$m" "$box" "$((bytes + ${#refs}))" || return $?
  {
    printf 'CREW-MIRROR 1 %s %s %s\n' "$(grep -c . <<<"$refs" || true)" "$bytes" "${head:--}"
    [ -z "$refs" ] || printf '%s\n' "$refs"
    [ -z "$bundle" ] || cat -- "$bundle"
  } | MIRROR_EXEC_S="$s" mirror_box_in "$box" -- bash --noprofile --norc -c "exec \"\${DUTY_DIR:-\$HOME/duty}/bin/crew-mirror-recv.sh\" $(printf '%q' "$repo")"
}

# _mirror_bytes_cap M — what one box may be sent of the copy at M in
# MIRROR_BYTES_WINDOW_S: MIRROR_BYTES_X times its seed (or the copy, before
# there is one), and never less than MIRROR_BYTES_MIN.
_mirror_bytes_cap() {
  local sz cap
  sz="$(stat -c %s "$(mirror_seed_dir "$1")/bundle" 2>/dev/null)"
  [[ "$sz" =~ ^[0-9]+$ ]] || sz="$(du -sb "$1" 2>/dev/null | awk '{print $1}')"
  [[ "$sz" =~ ^[0-9]+$ ]] || sz=0
  cap=$((sz * MIRROR_BYTES_X))
  [ "$cap" -ge "$MIRROR_BYTES_MIN" ] || cap="$MIRROR_BYTES_MIN"
  echo "$cap"
}

# _mirror_bytes_take M BOX N — N more bytes to BOX, written into its ledger
# ($M.bytes/BOX: `<epoch> <bytes>` a send); 1, said, and $M.overbudget/BOX
# (`<epoch> <sent> <cap> <n>`, the sentinel's reason) when they would pass
# its cap. Under the box's ledger lock ($M.bytes/BOX.lock: the seed's and the
# delta's paths hold different locks of the copy), written beside and renamed.
_mirror_bytes_take() {
  local m="$1" box="$2" n="$3" cap rc=0
  cap="$(_mirror_bytes_cap "$m")"
  mkdir -p "$m.bytes" || return 1
  (
    flock -w "$MIRROR_LEDGER_WAIT_S" 5 || { echo "mirror: $box: its byte count is held; fed later" >&2; exit "$MIRROR_DEFER"; }
    used="$(_mirror_bytes_used "$m" "$box")"
    now="$(date +%s)"
    if [ $((used + n)) -gt "$cap" ]; then
      echo "mirror: WARNING $box: $n more bytes would pass what it may be sent of this copy, $cap in $((MIRROR_BYTES_WINDOW_S / 3600))h ($used sent); not fed until that passes (crew mirror feed --force $box)" >&2
      mkdir -p "$m.overbudget" && _mirror_write "$m.overbudget/$box" "$now $used $cap $n"
      _mirror_refused "$m" "$box" bytes
      exit 1
    fi
    rm -f -- "$m.overbudget/$box"
    _mirror_write "$m.bytes/$box" "$(_mirror_bytes_kept "$m" "$box" "$now")
$now $n"
  ) 5>"$m.bytes/$box.lock" || rc=$?
  return "$rc"
}

_mirror_bytes_kept() { # M BOX NOW — the ledger's lines inside the window
  awk -v now="$3" -v w="$MIRROR_BYTES_WINDOW_S" '$1 ~ /^[0-9]+$/ && $2 ~ /^[0-9]+$/ && now - $1 < w' "$1.bytes/$2" 2>/dev/null
}
_mirror_bytes_used() { # M BOX — bytes sent BOX inside the window
  _mirror_bytes_kept "$1" "$2" "$(date +%s)" | awk '{ s += $2 } END { print s + 0 }'
}
_mirror_write() { # FILE TEXT — written beside FILE, then renamed over it
  local tmp
  tmp="$(mktemp "$1.XXXXXX")" || return 1
  if printf '%s\n' "$2" | sed '/^$/d' >"$tmp" && mv -f -- "$tmp" "$1"; then return 0; fi
  rm -f -- "$tmp"; return 1
}

# _mirror_overbudget_clear M BOX — the over-budget reason gone once the send
# it refused fits in the window again; looked at whenever the box is.
_mirror_overbudget_clear() {
  local m="$1" box="$2"
  [ -f "$m.overbudget/$box" ] || return 0
  (
    flock -w 30 5 || exit 0
    read -r _ _ _ n <"$m.overbudget/$box" 2>/dev/null || n=0
    [[ "${n:-}" =~ ^[0-9]+$ ]] || n=0
    [ $(( $(_mirror_bytes_used "$m" "$box") + n )) -gt "$(_mirror_bytes_cap "$m")" ] || rm -f -- "$m.overbudget/$box"
  ) 5>"$m.bytes/$box.lock"
}

# THE SEED: $m.seed is a link to a directory of seeds.d holding `bundle` and
# `refs` together; a new seed is written whole into a new directory and the
# link renamed onto it, so no reader ever pairs one seed's refs with another's
# bundle. A reader resolves the link once and holds $m.seed.lock shared while
# it reads; the builder holds it exclusive while it swaps and drops the old.
mirror_seed_dir() { readlink -f -- "$1.seed" 2>/dev/null; }
mirror_seed() {
  local repo="$1" m="$2" d at
  d="$(mirror_seed_dir "$m")"
  at="$(stat -c %Y "$d/refs" 2>/dev/null)"
  if [ -n "$d" ] && [[ "$at" =~ ^[0-9]+$ ]] && [ $(( $(date +%s) - at )) -lt "$MIRROR_SEED_MAX_S" ] && [ -s "$d/refs" ]; then
    return 0
  fi
  (
    flock -w 300 8 || exit 1
    flock -s -w 300 9 || exit 1
    mkdir -p "$m.seeds.d" || exit 1
    new="$(mktemp -d "$m.seeds.d/seed.XXXXXX")" || exit 1
    mirror_manifest "$m" >"$new/refs" || { rm -rf "$new"; exit 1; }
    if grep -q '^[0-9a-f]' "$new/refs"; then
      timeout -k 5 "$MIRROR_EXEC_S" git -C "$m" bundle create -q "$new/bundle" --all 2>/dev/null || { rm -rf "$new"; exit 1; }
    else
      : >"$new/bundle"
    fi
    if ! { ln -sfn "$new" "$m.seed.new" && mv -T "$m.seed.new" "$m.seed"; }; then
      rm -rf "$new" "$m.seed.new"; exit 1
    fi
    find "$m.seeds.d" -mindepth 1 -maxdepth 1 ! -path "$new" -exec rm -rf {} + 2>/dev/null
    exit 0
  ) 8>"$m.seed.lock" 9>"$m.lock"
}

# mirror_tips_clean — stdin: what a box said its replica holds; stdout: only
# `<sha> refs/(heads|tags|pull)/…` and `HEAD refs/heads/…` lines. Anything
# else (`:/regex`, `HEAD~9999`, `@{…}`) would make the copy's git walk or
# resolve it, so it never reaches git. More than MIRROR_TIPS_LINES lines: 1.
mirror_tips_clean() {
  local raw n
  raw="$(cat)"
  n="$(grep -c . <<<"$raw" || true)"
  if [ "$n" -gt "$MIRROR_TIPS_LINES" ]; then
    echo "mirror: the replica named $n refs, more than $MIRROR_TIPS_LINES; not read" >&2
    return 1
  fi
  grep -E '^([0-9a-f]{40}([0-9a-f]{24})? refs/(heads|tags|pull)/[!-~]+|HEAD refs/heads/[!-~]+)$' <<<"$raw" || true
}

# _mirror_delta M TIPS WANT DIR — DIR/delta.bundle of what WANT's moved refs
# need beyond what TIPS' ids the copy holds (none when nothing new is
# needed). The caller holds the copy's lock shared; each git under a deadline.
# _mirror_have M TIPS — `^<id>` for each of TIPS' ids the copy holds.
_mirror_have() {
  awk 'NF == 2 && $1 != "HEAD" {print $1}' <<<"$2" | sort -u \
    | timeout -k 5 "$MIRROR_EXEC_S" git -C "$1" cat-file --batch-check='%(objectname)' 2>/dev/null \
    | awk 'NF == 1 {print "^" $1}'
}

_mirror_delta() {
  local m="$1" tips="$2" want="$3" dir="$4" changed have
  rm -f "$dir/delta.bundle"
  printf '%s\n' "$tips" >"$dir/tips"
  changed="$(awk 'NR == FNR { if ($1 != "HEAD") had[$2] = $1; next }
                  $1 != "HEAD" && had[$2] != $1 { print $2 }' "$dir/tips" - <<<"$want")"
  have="$(_mirror_have "$m" "$tips")"
  [ -n "$changed" ] || return 0
  { printf '%s\n' "$changed"; [ -z "$have" ] || printf '%s\n' "$have"; } \
    | timeout -k 5 "$MIRROR_EXEC_S" git -C "$m" bundle create -q "$dir/delta.bundle" --stdin 2>/dev/null \
    || rm -f "$dir/delta.bundle"
  return 0
}

# The wait before BOX is fed REPO again, after a feed that failed.
_mirror_backoff_file() { printf '%s.backoff/%s\n' "$1" "$2"; }
mirror_backoff_left() { # M BOX — seconds still to wait (0: feed)
  local f until
  f="$(_mirror_backoff_file "$1" "$2")"
  read -r until _ 2>/dev/null <"$f" || { echo 0; return; }
  [[ "$until" =~ ^[0-9]+$ ]] || { echo 0; return; }
  echo $(( until > $(date +%s) ? until - $(date +%s) : 0 ))
}
_mirror_backoff_set() { # M BOX
  local f wait
  f="$(_mirror_backoff_file "$1" "$2")"
  read -r _ wait 2>/dev/null <"$f" || wait=0
  [[ "$wait" =~ ^[0-9]+$ ]] && [ "$wait" -gt 0 ] && wait=$((wait * 2)) || wait="$MIRROR_BACKOFF_S"
  [ "$wait" -le "$MIRROR_BACKOFF_MAX_S" ] || wait="$MIRROR_BACKOFF_MAX_S"
  mkdir -p "$(dirname "$f")" && printf '%s %s\n' "$(( $(date +%s) + wait ))" "$wait" >"$f"
}

# _mirror_turn_spent — 0 when the box being fed has used half its budget
# for this turn or more, in its own execs' time (never a lock's wait, a
# fetch or the host building a seed).
_mirror_turn_spent() {
  [ -n "$MIRROR_TURN_FILE" ] && [ "$(_mirror_turn_used)" -ge $((MIRROR_BOX_BUDGET_S * 500)) ]
}

# _mirror_box_dir — the fleet's per-box state, across its copies.
_mirror_box_dir() {
  local fleet
  fleet="$(mirror_fleet 2>/dev/null)" || return 1
  printf '%s/mirrors/%s/boxes\n' "$HOST_STATE_DIR" "$fleet"
}

mirror_feed() {
  local box="$1" repo="$2" m tips left rc=0
  m="$(mirror_path "$repo")" || return 2
  [[ "$box" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$ ]] || { echo "mirror: '$box' is not a box name" >&2; return 2; }
  mkdir -p "$m.bytes" && _mirror_overbudget_clear "$m" "$box"
  if [ "$MIRROR_FORCE" = 1 ]; then
    # The operator's: the wait, the byte count, the refs last sent and the
    # box's time, over.
    rm -f -- "$(_mirror_backoff_file "$m" "$box")" "$m.bytes/$box" "$m.overbudget/$box" "$m.sent/$box" "$m.refused/$box" \
      "$(_mirror_box_dir)/$box.time" "$(_mirror_box_dir)/$box.overtime"
  else
    left="$(mirror_backoff_left "$m" "$box")"
    if [ "$left" -gt 0 ]; then
      echo "mirror: $box: $repo waits ${left}s more after a failed feed" >&2
      return 1
    fi
  fi
  # Not past its time (the operator's --force reset it above).
  if _mirror_time_over "$box"; then return 1; fi
  mirror_fresh "$repo" || return 1
  _mirror_feed_tips "$box" "$repo" "$m" || rc=$?
  # Put off is not a failure (no wait, no unfed count): its time is counted.
  [ "$rc" -eq "$MIRROR_DEFER" ] || _mirror_unfed "$m" "$box" "$rc"
  return "$rc"
}

_mirror_feed_tips() { # BOX REPO M
  local box="$1" repo="$2" m="$3" tips rc=0
  tips="$(MIRROR_EXEC_S="$MIRROR_TIPS_S" mirror_box_in "$box" -- bash --noprofile --norc -c "exec \"\${DUTY_DIR:-\$HOME/duty}/bin/crew-mirror-recv.sh\" --tips $(printf '%q' "$repo")" </dev/null)" || rc=$?
  [ "$rc" -ne "$MIRROR_DEFER" ] || return "$MIRROR_DEFER"
  if [ "$rc" -ne 0 ] || ! tips="$(mirror_tips_clean <<<"$tips")"; then
    echo "mirror: $box: its replica of $repo could not be read" >&2
    _mirror_backoff_set "$m" "$box"
    return 1
  fi
  # From the copy's refs through the last send, one shared lock: a fetch
  # waits, and what is sent is what was compared.
  (
    # Held by a fetch or the repack: put off, never the box's failure.
    flock -s -w "$MIRROR_LOCK_WAIT_S" 7 || { echo "mirror: $repo: the copy is held by a fetch or its repack; $box is fed later" >&2; exit "$MIRROR_DEFER"; }
    _mirror_feed_locked "$box" "$repo" "$m" "$tips"
  ) 7>"$m.lock"
}

# _mirror_unfed M BOX RC — feeds in a row that failed, and since when
# ($m.unfed/BOX: `<n> <epoch>`); gone on a feed that lands. The sentinel
# reads it (floor/mirror.py): UNFED_TRIES of them is Needs you.
_mirror_unfed() {
  local f="$1.unfed/$2" n=0 since
  if [ "$3" -eq 0 ]; then rm -f -- "$f"; return 0; fi
  read -r n since 2>/dev/null <"$f" || true
  [[ "${n:-}" =~ ^[0-9]+$ ]] || n=0
  [[ "${since:-}" =~ ^[0-9]+$ ]] || since="$(date +%s)"
  mkdir -p "$1.unfed" && printf '%s %s\n' "$((n + 1))" "$since" >"$f"
}

# mirror_box_reset BOX — BOX's seeds, wait, unfed count, bytes, refs last
# sent and time, in every copy of
# this fleet, forgotten: a box removed, or hired again, starts over.
mirror_box_reset() {
  local box="$1" fleet d
  [[ "$box" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$ ]] || return 0
  fleet="$(mirror_fleet 2>/dev/null)" || return 0
  d="$HOST_STATE_DIR/mirrors/$fleet"
  [ -d "$d" ] || return 0
  rm -f -- "$d"/*/*.git.seeds-sent/"$box" "$d"/*/*.git.backoff/"$box" "$d"/*/*.git.unfed/"$box" \
    "$d"/*/*.git.bytes/"$box" "$d"/*/*.git.bytes/"$box".lock "$d"/*/*.git.overbudget/"$box" \
    "$d"/*/*.git.sent/"$box" "$d"/*/*.git.refused/"$box" "$d/boxes/$box.time" "$d/boxes/$box.time.lock" "$d/boxes/$box.overtime"
}

# _mirror_refused M BOX REASON — a refusal that stands ($M.refused/BOX:
# `<epoch> <seeds|bytes>`): a "current" answer does not undo it.
_mirror_refused() { mkdir -p "$1.refused" && _mirror_write "$1.refused/$2" "$(date +%s) $3"; }
_mirror_refusal() { # M BOX — the standing refusal's reason, inside its window
  local at why w
  read -r at why 2>/dev/null <"$1.refused/$2" || return 1
  [[ "$at" =~ ^[0-9]+$ ]] || return 1
  case "$why" in seeds) w="$MIRROR_SEEDS_WINDOW_S" ;; bytes) w="$MIRROR_BYTES_WINDOW_S" ;; *) return 1 ;; esac
  [ $(( $(date +%s) - at )) -lt "$w" ] || { rm -f -- "$1.refused/$2"; return 1; }
  echo "$why"
}
_mirror_seeds_capped() { # M BOX — 0 when BOX has taken its seeds of M in the window
  [ "$MIRROR_FORCE" != 1 ] || return 1
  [ "$(awk -v now="$(date +%s)" -v w="$MIRROR_SEEDS_WINDOW_S" '$1 ~ /^[0-9]+$/ && now - $1 < w' "$1.seeds-sent/$2" 2>/dev/null | grep -c .)" -ge "$MIRROR_SEEDS_MAX" ]
}
_mirror_far_behind() { # M HAVE — 0 when the tips the copy holds (`^<id>` lines) miss
  # more than MIRROR_DELTA_SEED_PCT of its commits: a delta that is a seed.
  local all behind
  all="$(timeout -k 5 "$MIRROR_EXEC_S" git -C "$1" rev-list --count --all 2>/dev/null)" || return 1
  # shellcheck disable=SC2046 # one `^<id>` a word
  behind="$(timeout -k 5 "$MIRROR_EXEC_S" git -C "$1" rev-list --count --all $(tr '\n' ' ' <<<"$2") 2>/dev/null)" || return 1
  [ $((behind * 100)) -gt $((all * MIRROR_DELTA_SEED_PCT)) ]
}

_mirror_feed_locked() {
  local box="$1" repo="$2" m="$3" tips="$4" want tmp rc=0 bytes=0 seeded="" why="" sb db key refused t0
  # The refs it had before the last feed it accepted, reported again: it did
  # not take what it said it took. A failure, not a fresh delta.
  key="$(sort <<<"$tips" | sha256sum | awk '{print $1}')"
  if [ "$(cat "$m.sent/$box" 2>/dev/null)" = "$key" ]; then
    echo "mirror: $box: its replica of $repo reports the refs it had before the last feed it accepted; not fed again (crew mirror feed --force $box)" >&2
    _mirror_backoff_set "$m" "$box"
    return 1
  fi
  tmp="$(mktemp -d)" || return 1
  # Nothing there yet, or nothing the copy knows (tips it never held: a
  # stale or a made-up replica): the cached seed first, counted, then the
  # delta since it — never a whole-repository delta made for this box.
  if ! grep -q '^[0-9a-f]' <<<"$tips"; then
    why="it holds nothing yet"
  elif [ -z "$(_mirror_have "$m" "$tips")" ]; then
    why="the copy knows none of its tips"
  fi
  if [ -n "$why" ]; then
    _mirror_seed_send "$box" "$repo" "$m" "$tmp" "$why" || rc=$?
    [ "$rc" -ne "$MIRROR_DEFER" ] || { rm -rf "$tmp"; return "$MIRROR_DEFER"; }
    [ "$rc" -eq 0 ] || { rm -rf "$tmp"; _mirror_backoff_set "$m" "$box"; return 1; }
    if [ -s "$tmp/seed.sent" ]; then
      read -r sb <"$tmp/seed.sent"; bytes="$sb"
      seeded=" (seeded, $bytes bytes)"
    fi
    tips="$(cat "$tmp/seed.refs")"
  fi
  want="$(mirror_manifest "$m")" || { rm -rf "$tmp"; return 1; }
  if [ "$(sort <<<"$want")" = "$(sort <<<"$tips")" ]; then
    rm -rf "$tmp"
    # Current, but what it asked for last was refused: the wait and the
    # count stand (a box alternating a seed's ask with "current").
    if [ -z "$seeded" ] && refused="$(_mirror_refusal "$m" "$box")"; then
      echo "mirror: $box: $repo current, but its last ask was refused ($refused); its wait and failed count stand" >&2
      return "$MIRROR_DEFER"
    fi
    rm -f "$(_mirror_backoff_file "$m" "$box")"
    if [ -n "$seeded" ]; then _mirror_sent "$m" "$box" "$key"; rm -f -- "$m.refused/$box"; else rm -f -- "$m.sent/$box"; fi
    echo "mirror: $box: $repo current$seeded"
    return 0
  fi
  # Nothing built for what would be refused: past its byte budget, or past
  # its seed cap asking (tips far behind, or the root) for a seed.
  if [ -z "$seeded" ]; then
    if [ "$(_mirror_bytes_used "$m" "$box")" -ge "$(_mirror_bytes_cap "$m")" ]; then
      echo "mirror: WARNING $box: sent all it may be sent of $repo in $((MIRROR_BYTES_WINDOW_S / 3600))h; nothing built for it (crew mirror feed --force $box)" >&2
      _mirror_refused "$m" "$box" bytes
      rm -rf "$tmp"; _mirror_backoff_set "$m" "$box"; return 1
    fi
    if _mirror_seeds_capped "$m" "$box" && _mirror_far_behind "$m" "$(_mirror_have "$m" "$tips")"; then
      echo "mirror: WARNING $box: its tips of $repo are far behind the copy, a seed asked for past its $MIRROR_SEEDS_MAX in $((MIRROR_SEEDS_WINDOW_S / 3600))h; nothing built for it (crew mirror feed --force $box)" >&2
      _mirror_refused "$m" "$box" seeds
      rm -rf "$tmp"; _mirror_backoff_set "$m" "$box"; return 1
    fi
  fi
  # The host's work on what its tips chose is the box's time too.
  t0="${EPOCHREALTIME/./}"
  _mirror_delta "$m" "$tips" "$want" "$tmp" || { rm -rf "$tmp"; return 1; }
  # A delta near the seed's size is a seed asked for another way: the cached
  # one, counted, instead.
  db=0
  [ ! -s "$tmp/delta.bundle" ] || db="$(stat -c %s "$tmp/delta.bundle")"
  if [ -z "$seeded" ] && [ "$db" -ge "$MIRROR_DELTA_SEED_MIN" ] && mirror_seed "$repo" "$m" \
     && sb="$(stat -c %s "$(mirror_seed_dir "$m")/bundle" 2>/dev/null)" \
     && [ $((db * 100)) -gt $((sb * MIRROR_DELTA_SEED_PCT)) ]; then
    rc=3
  fi
  _mirror_time_charge "$box" $(( (${EPOCHREALTIME/./} - t0) / 1000 )) host
  if [ "$rc" -ne 3 ]; then
    # No bundle: nothing new to send (deletions, or refs onto objects the box
    # holds). If it does lack one, the receiver says so (3).
    mirror_send "$box" "$repo" "$want" "$( [ -s "$tmp/delta.bundle" ] && echo "$tmp/delta.bundle")" >/dev/null || rc=$?
    bytes=$((bytes + db))
  fi
  if [ "$rc" -eq 3 ]; then
    rc=0
    [ -n "$why" ] || why="its delta needs objects it lacks, or nearly the whole repository"
    _mirror_seed_send "$box" "$repo" "$m" "$tmp" "$why" || rc=$?
    if [ "$rc" -eq 0 ] && [ -s "$tmp/seed.sent" ]; then
      read -r sb <"$tmp/seed.sent"; bytes=$((bytes + sb))
      _mirror_delta "$m" "$(cat "$tmp/seed.refs")" "$want" "$tmp" || rc=1
      [ "$rc" -ne 0 ] || mirror_send "$box" "$repo" "$want" "$( [ -s "$tmp/delta.bundle" ] && echo "$tmp/delta.bundle")" >/dev/null || rc=$?
    fi
  fi
  rm -rf "$tmp"
  [ "$rc" -ne "$MIRROR_DEFER" ] || return "$MIRROR_DEFER"
  if [ "$rc" -ne 0 ]; then
    echo "mirror: $box: the feed of $repo was refused (rc $rc)" >&2
    _mirror_backoff_set "$m" "$box"
    return 1
  fi
  rm -f "$(_mirror_backoff_file "$m" "$box")" "$m.refused/$box"
  _mirror_sent "$m" "$box" "$key"
  echo "mirror: $box: $repo fed ($bytes bytes)"
}

_mirror_sent() { mkdir -p "$1.sent" && echo "$3" >"$1.sent/$2"; } # M BOX KEY

# _mirror_seed_send BOX REPO M DIR [WHY] — the cached seed, as it stands,
# to BOX: DIR/seed.refs gets its refs and DIR/seed.sent its size. At most
# MIRROR_SEEDS_MAX seeds a box TOOK (its receiver said 0) in
# MIRROR_SEEDS_WINDOW_S; whatever it answers, every byte is in its byte
# budget (mirror_send). A pass or a wake starts MIRROR_PASS_SEEDS_MAX seeds,
# counted when sent. The send's deadline grows with the seed
# (MIRROR_SEED_EXEC_S, or MIRROR_EXEC_S and a second a MIRROR_SEED_RATE bytes)
# up to MIRROR_SEED_CEIL_S, and it starts only when that fits in the pass's
# time left (else the box's, on a wake): else it is put off (MIRROR_DEFER).
# MIRROR_FORCE=1 lifts the cap and the quota, not the ceiling.
_mirror_seed_send() {
  local box="$1" repo="$2" m="$3" dir="$4" why="${5:-}" f now kept n rc=0
  f="$m.seeds-sent/$box"
  now="$(date +%s)"
  kept="$(awk -v now="$now" -v w="$MIRROR_SEEDS_WINDOW_S" '$1 ~ /^[0-9]+$/ && now - $1 < w' "$f" 2>/dev/null)"
  n="$(grep -c . <<<"$kept" || true)"
  if [ "$n" -ge "$MIRROR_SEEDS_MAX" ] && [ "$MIRROR_FORCE" != 1 ]; then
    echo "mirror: WARNING $box: asked for a whole seed of $repo $n times in $((MIRROR_SEEDS_WINDOW_S / 3600))h${why:+ ($why)}; not sent again until that passes (crew mirror feed --force $box)" >&2
    _mirror_refused "$m" "$box" seeds
    return 1
  fi
  if [ -n "$MIRROR_PASS_SEEDS" ] && [ "$MIRROR_FORCE" != 1 ] \
     && [ "$(grep -c . "$MIRROR_PASS_SEEDS" 2>/dev/null || true)" -ge "$MIRROR_PASS_SEEDS_MAX" ]; then
    echo "mirror: $box: its seed of $repo waits for the next tick (this pass sent its $MIRROR_PASS_SEEDS_MAX)" >&2
    _mirror_turn_spent || printf '%s\n' "$box" >>"$MIRROR_PASS_SEEDS.deferred"
    return "$MIRROR_DEFER"
  fi
  mirror_seed "$repo" "$m" || { echo "mirror: $repo: the seed could not be built" >&2; return 1; }
  (
    flock -s -w 300 6 || exit 1
    d="$(mirror_seed_dir "$m")"
    [ -n "$d" ] && [ -f "$d/refs" ] || exit 1
    cp -- "$d/refs" "$dir/seed.refs" || exit 1
    [ -s "$d/bundle" ] || exit 0
    sz="$(stat -c %s "$d/bundle")"
    s="$MIRROR_SEED_EXEC_S"
    if ! [[ "$s" =~ ^[0-9]+$ ]]; then
      s=$((MIRROR_EXEC_S + sz / MIRROR_SEED_RATE))
      [ "$s" -le "$MIRROR_SEED_CEIL_S" ] || s="$MIRROR_SEED_CEIL_S"
    fi
    lim="$MIRROR_PASS_DEADLINE_AT"
    if [ -n "$lim" ] && [ $((lim - SECONDS)) -lt "$s" ]; then
      echo "mirror: $box: its seed of $repo ($sz bytes, up to ${s}s) does not fit in the $((lim - SECONDS))s this tick has left; put off" >&2
      # First in line next pass — unless the box's own time put it off.
      [ -z "$MIRROR_PASS_SEEDS" ] || _mirror_turn_spent || printf '%s\n' "$box" >>"$MIRROR_PASS_SEEDS.deferred"
      exit "$MIRROR_DEFER"
    fi
    # Within its byte budget, then counted when sent, whatever the box answers.
    refs="$(awk 'NF == 2 && $1 != "HEAD"' "$d/refs")"
    _mirror_bytes_take "$m" "$box" "$((sz + ${#refs}))" || exit $?
    [ -z "$MIRROR_PASS_SEEDS" ] || printf '%s\n' "$box" >>"$MIRROR_PASS_SEEDS"
    # Its own deadline, inside the pass's time, not cut by the box's budget.
    MIRROR_BYTES_TAKEN=1 MIRROR_SEND_DEADLINE="$s" MIRROR_TURN_CAP=0 \
      MIRROR_TIME_FREE_MS=$((sz * 1000 / MIRROR_SEED_RATE)) mirror_send "$box" "$repo" "$(cat "$d/refs")" "$d/bundle" >/dev/null \
      || { echo "mirror: $box: the seed of $repo was refused" >&2; exit 1; }
    echo "$sz" >"$dir/seed.sent"
  ) 6>"$m.seed.lock" || rc=$?
  [ "$rc" -eq 0 ] || return "$rc"
  # Its cap counts the seeds it took.
  [ ! -s "$dir/seed.sent" ] || { mkdir -p "$m.seeds-sent" && { [ -z "$kept" ] || printf '%s\n' "$kept"; echo "$now"; } >"$f"; }
  return 0
}

# mirror_forget [FLEET] — the fleet's host copies, gone (fleet rm; the switch off).
mirror_forget() {
  local fleet="${1:-}" d
  [ -n "$fleet" ] || fleet="$(mirror_fleet 2>/dev/null)" || return 0
  [[ "$fleet" =~ ^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$ ]] || return 0
  d="$HOST_STATE_DIR/mirrors/$fleet"
  [ -d "$d" ] || return 0
  rm -rf -- "$d" && echo "mirror: the host copies of fleet $fleet removed ($d)"
}

# mirror_feed_member NAME — every repository of the fleet into NAME's box,
# once per process (a wake and the pass that follows it feed once).
# Every exec into it ends by MIRROR_BOX_BUDGET_S from the first (a seed
# excepted, on a deadline scaled to it): a slow box costs the tick that, then
# waits (mirror_feed). rc 1 when any repository was not fed, or put off.
mirror_feed_member() {
  local name="$1" repo rc=0 own="" turn
  mirror_enabled || return 0
  [ -z "${MIRROR_FED[$name]:-}" ] || return 0
  # One turn a tick, fed or not.
  MIRROR_FED[$name]=1
  # Past its time it is not fed (--force: mirror_feed starts it over).
  if [ "$MIRROR_FORCE" != 1 ] && _mirror_time_over "$name"; then return 1; fi
  turn="$(mktemp)" || return 1
  local MIRROR_TURN_FILE="$turn"
  # A wake (no pass) is a pass of one box: its own seed quota and its own
  # MIRROR_PASS_BUDGET_S for a seed to fit in, the same as a pass's.
  if [ -z "$MIRROR_PASS_SEEDS" ]; then
    own="$(mktemp)" || { rm -f -- "$turn"; return 1; }
    local MIRROR_PASS_SEEDS="$own" MIRROR_PASS_DEADLINE_AT=$((SECONDS + MIRROR_PASS_BUDGET_S))
  fi
  while IFS= read -r repo; do
    [ -n "$repo" ] || continue
    mirror_feed "$name" "$repo" || rc=1
  done < <(mirror_repos)
  rm -f -- "$turn"
  [ -z "$own" ] || rm -f -- "$own" "$own.deferred"
  # Every repository fed or current: it has recovered (floor/mirror.py).
  [ "$rc" -ne 0 ] || rm -f -- "$(_mirror_box_dir)/$name.overtime"
  return "$rc"
}

# mirror_pass DRY — the host tick's step: fetch each copy, then feed every
# running member that this tick did not feed already. Neither holds the tick
# past its budget (MIRROR_PASS_BUDGET_S each, plus the one fetch or box under
# way): the copies fetched longest ago go first, and the feeds start at the
# box the last pass did not reach (or whose seed it put off), so a slow box
# or repository is never first every tick and no box waits behind it for
# ever. $HOST_STATE_DIR/mirrors/<fleet>/pass.next keeps where to start.
mirror_pass() {
  local dry="${1:-0}" repo name out fleet next_f start=0 n i k deadline seeds next="" left names=() repos=()
  if ! mirror_enabled; then
    [ "$dry" -eq 1 ] || mirror_forget "" | sed 's/^/  /'
    return 0
  fi
  if [ "$dry" -eq 1 ]; then echo "  mirror: would fetch $(mirror_repos | paste -sd' ' -) and feed every running member"; return 0; fi
  fleet="$(mirror_fleet 2>&1)" || { echo "  $fleet"; return 0; }
  next_f="$HOST_STATE_DIR/mirrors/$fleet/pass.next"
  # The stalest copy first.
  while IFS= read -r repo; do
    [ -n "$repo" ] || continue
    repos+=("$repo")
  done < <(mirror_repos | while IFS= read -r repo; do
             at="$(cat "$(mirror_path "$repo" 2>/dev/null).synced" 2>/dev/null)"
             [[ "$at" =~ ^[0-9]+$ ]] || at=0
             printf '%s %s\n' "$at" "$repo"
           done | sort -n -k1,1 -s | awk '{print $2}')
  deadline=$((SECONDS + MIRROR_PASS_BUDGET_S))
  for repo in "${repos[@]}"; do
    if [ "$SECONDS" -ge "$deadline" ]; then
      echo "  mirror: this tick's ${MIRROR_PASS_BUDGET_S}s for fetches are spent; $repo and the rest are fetched first next tick"
      break
    fi
    mirror_sync "$repo" 2>&1 | sed 's/^/  /'
  done
  while read -r name _; do
    [ -n "$name" ] || continue
    [ "$(box_state "$name")" = running ] || continue
    names+=("$name")
  done < <(read_roster)
  n="${#names[@]}"
  if [ "$n" -gt 0 ] && [ -s "$next_f" ]; then
    read -r next <"$next_f" || true
    for ((i = 0; i < n; i++)); do [ "${names[i]}" != "$next" ] || { start="$i"; break; }; done
    next=""
  fi
  out="$(mktemp)" || return 0
  seeds="$(mktemp)" || { rm -f -- "$out"; return 0; }
  deadline=$((SECONDS + MIRROR_PASS_BUDGET_S))
  for ((k = 0; k < n; k++)); do
    name="${names[(start + k) % n]}"
    if [ "$SECONDS" -ge "$deadline" ]; then
      echo "  mirror: this tick's ${MIRROR_PASS_BUDGET_S}s for feeds are spent; $name and $((n - k - 1)) more are first in line next tick"
      next="$name"
      break
    fi
    # In this shell, not a pipe's: the fed-once mark (MIRROR_FED) is kept.
    MIRROR_PASS_SEEDS="$seeds" MIRROR_PASS_DEADLINE_AT="$deadline" mirror_feed_member "$name" >"$out" 2>&1
    sed 's/^/  /' "$out"
  done
  # A box whose seed was put off goes first; else the first not reached.
  [ ! -s "$seeds.deferred" ] || read -r next <"$seeds.deferred" || true
  if [ -n "$next" ]; then
    mkdir -p "${next_f%/*}" && printf '%s\n' "$next" >"$next_f"
  else
    rm -f -- "$next_f"
  fi
  # The daily repack, after the feeds and never in their path, inside what
  # is left of the pass's budget; with too little left, a later pass's.
  for repo in "${repos[@]}"; do
    left=$((deadline - SECONDS))
    if [ "$left" -lt "$MIRROR_GC_MIN_S" ]; then
      mirror_gc_due "$repo" && echo "  mirror: $repo: its repack waits for a pass with ${MIRROR_GC_MIN_S}s to spare"
      continue
    fi
    [ "$left" -le "$MIRROR_GC_EXEC_S" ] || left="$MIRROR_GC_EXEC_S"
    MIRROR_GC_EXEC_S="$left" mirror_gc "$repo" 2>&1 | sed 's/^/  /'
  done
  rm -f -- "$out" "$seeds" "$seeds.deferred"
  return 0
}

# mirror_status — one line per repository: where the copy is and how old.
mirror_status() {
  local repo m at
  if mirror_enabled; then echo "host mirror: on (HOST_MIRROR=1)"; else echo "host mirror: off (set HOST_MIRROR=1 in fleet.conf to turn it on)"; fi
  while IFS= read -r repo; do
    [ -n "$repo" ] || continue
    m="$(mirror_path "$repo")" || continue
    at="$(cat "$m.synced" 2>/dev/null)"
    if [[ "$at" =~ ^[0-9]+$ ]]; then
      echo "  $repo: $m, fetched $(( $(date +%s) - at ))s ago, $(git -C "$m" for-each-ref refs/heads refs/tags refs/pull | wc -l) refs"
    else
      echo "  $repo: $m, never fetched"
    fi
  done < <(mirror_repos)
}
