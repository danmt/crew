#!/usr/bin/env bash
# fleet-floor/test/run.sh — test the collector and the page with no fleet.
#
#   fleet-floor/test/run.sh [--no-browser]                 every part, one after another
#   fleet-floor/test/run.sh [--no-browser] --part <name>   one part (a,b for several)
#   fleet-floor/test/run.sh [--no-browser] --changed <ref> the parts a diff against <ref> needs
#   fleet-floor/test/run.sh --print-parts [--changed <ref> | --paths-from <file|->]
#
# The suite is four PARTS (#902), each its own process with its own scratch
# dir, stub state, operator config and collectors, so no part reads another's
# leftovers and CI runs them side by side:
#
#   collector  the Python suites, floor/*.sh (but workspaces.sh) and boxside.sh
#   cli        cli.sh: `crew floor` itself
#   page       the walk-count ledger, the browser walk and DEMO (the sandbox)
#   page-live  workspaces.sh (its two walks), then stale, churn, transition,
#              stopped, hired, the world (world.js, world-stress.js) and the
#              phone app (phone.js), each
#              on a collector of its own
#
# test/parts.map says which parts a changed path needs; a path it does not
# name runs every part, so a missing row costs time, never coverage. Each part
# prints its wall time, and a run of several prints them side by side.
#
# A stub `box` CLI (test/stub-box) stands in for Incus, driven by
# test/fixtures/fleet.txt, so every box state the floor must render — running,
# stopped, unreachable, wedged, cron-silent, paused, freshly hired with no
# sessions, unauthenticated, and a box whose log is hostile or corrupt — is
# reachable here instead of only on a real host. The drill covers the other
# half (drill/rehearsal-app.sh: the same assertions against real boxes).
#
# The browser half needs playwright-core; it is SKIPPED, loudly, when absent,
# because a silently-skipped UI test reads exactly like a passing one.
# The source-path directive below makes each `source "$HERE/floor/<m>.sh"`
# resolve, so shellcheck can see that the helpers defined here ARE called
# from the module suites and stops reporting every one as unreachable.
# A line must never OPEN with the word after a `#` being `shellcheck`: that
# parses as a directive and reds the whole file (SC1073).
# shellcheck source-path=SCRIPTDIR
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FLOOR="$(dirname "$HERE")"
# Whatever a part starts — a collector, a hanging stub box's `sleep 120` —
# dies with the run, however the run ends (shared/test/reap.sh).
# shellcheck source=shared/test/reap.sh
source "$(dirname "$FLOOR")/shared/test/reap.sh"
test_reap_supervise "$@"

PARTS_ALL=(collector cli page page-live)
PARTS_MAP="${FLOOR_TEST_PARTS_MAP:-$HERE/parts.map}"

usage() { sed -n '4,7p' "$HERE/run.sh" | sed 's/^# \{0,1\}//'; }
die2() { echo "run.sh: $*" >&2; exit 2; }

BROWSER=1
PART="" CHANGED="" PATHS_FROM="" PRINT_PARTS=0
while [ $# -gt 0 ]; do
  case "$1" in
    --no-browser) BROWSER=0 ;;
    --part) [ -n "${2:-}" ] || die2 "--part needs a name (${PARTS_ALL[*]})"; PART="${PART:+$PART,}$2"; shift ;;
    --part=*) PART="${PART:+$PART,}${1#--part=}" ;;
    --changed) [ -n "${2:-}" ] || die2 "--changed needs a git ref"; CHANGED="$2"; shift ;;
    --changed=*) CHANGED="${1#--changed=}" ;;
    --paths-from) [ -n "${2:-}" ] || die2 "--paths-from needs a file or -"; PATHS_FROM="$2"; shift ;;
    --print-parts) PRINT_PARTS=1 ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; die2 "unknown argument: $1" ;;
  esac
  shift
done
[ -n "$PART" ] && [ -n "$CHANGED$PATHS_FROM" ] && die2 "--part and --changed/--paths-from choose the parts two ways; pass one"
[ -n "$CHANGED" ] && [ -n "$PATHS_FROM" ] && die2 "--changed and --paths-from both name the paths; pass one"

is_part() { local p; for p in "${PARTS_ALL[@]}"; do [ "$p" = "$1" ] && return 0; done; return 1; }

# parts_for <path> — the parts one repository-relative path needs, one per
# line, read from parts.map: <pattern><TAB><parts>, the FIRST matching rule
# decides, `all` and `none` mean what they say, and no matching rule is `all`.
# A part name the map misspells stops the run rather than dropping a part.
parts_for() {
  local path="$1" pattern parts p
  while IFS=$'\t' read -r pattern parts; do
    [ -n "$pattern" ] || continue
    case "$pattern" in '#'*) continue ;; esac
    # shellcheck disable=SC2053  # the rule's text IS a pattern; matching it as one is the point
    [[ "$path" == $pattern ]] || continue
    case "$parts" in
      all) printf '%s\n' "${PARTS_ALL[@]}" ;;
      none) ;;
      *) for p in ${parts//,/ }; do
           is_part "$p" || die2 "parts.map: '$pattern' names no part '$p' (${PARTS_ALL[*]})"
           echo "$p"
         done ;;
    esac
    return 0
  done <"$PARTS_MAP"
  printf '%s\n' "${PARTS_ALL[@]}"
}

# select_parts — read paths on stdin, print the parts they need in the suite's
# own order. No paths at all is doubt, and doubt runs everything.
select_parts() {
  local path any=0 p want=""
  while IFS= read -r path; do
    [ -n "$path" ] || continue
    any=1
    want="$want $(parts_for "$path" | tr '\n' ' ')" || exit 2
  done
  [ "$any" -eq 1 ] || { printf '%s\n' "${PARTS_ALL[@]}"; return 0; }
  for p in "${PARTS_ALL[@]}"; do
    case " $want " in *" $p "*) echo "$p" ;; esac
  done
}

# changed_paths <ref> — every path that differs between the merge base of
# <ref> and HEAD and the working tree, untracked files included, so a run
# before a commit sees what it is about to commit.
changed_paths() {
  local root base
  root="$(git -C "$HERE" rev-parse --show-toplevel 2>/dev/null)" || return 1
  base="$(git -C "$root" merge-base "$1" HEAD 2>/dev/null)" || return 1
  git -C "$root" diff --name-only "$base" -- || return 1
  git -C "$root" ls-files --others --exclude-standard
}

fmt_wall() { printf '%dm%02ds' $(($1 / 60)) $(($1 % 60)); }

# ---- more than one part: run each as its own process ----------------------
# A part is a separate `run.sh --part X`, not a function in this shell, so the
# one thing that made the old single script leak — a sourced file re-exporting
# FLOOR_STATE, a collector the previous block left polling — cannot reach the
# next part by construction.
if [ -z "$PART" ] || [ "$PART" != "${PART%%,*}" ] || [ "$PRINT_PARTS" -eq 1 ]; then
  if [ -n "$PART" ]; then
    SELECTED=()
    for _p in ${PART//,/ }; do is_part "$_p" || die2 "no part '$_p' (${PARTS_ALL[*]})"; SELECTED+=("$_p"); done
  elif [ -n "$CHANGED$PATHS_FROM" ]; then
    if [ -n "$CHANGED" ]; then
      if ! _paths="$(changed_paths "$CHANGED")"; then
        echo "run.sh: could not diff against '$CHANGED'; running every part" >&2
        _paths=""
      fi
    elif [ "$PATHS_FROM" = - ]; then _paths="$(cat)"
    else [ -r "$PATHS_FROM" ] || die2 "cannot read $PATHS_FROM"; _paths="$(cat "$PATHS_FROM")"; fi
    # A misspelled map row fails the selection, and the run with it, rather
    # than running a selection the map never meant.
    _sel="$(select_parts <<<"$_paths")" || exit 2
    SELECTED=()
    [ -z "$_sel" ] || mapfile -t SELECTED <<<"$_sel"
  else
    SELECTED=("${PARTS_ALL[@]}")
  fi
  if [ "$PRINT_PARTS" -eq 1 ]; then
    [ "${#SELECTED[@]}" -eq 0 ] || printf '%s\n' "${SELECTED[@]}"
    exit 0
  fi
  if [ "${#SELECTED[@]}" -eq 0 ]; then
    echo "== no part covers the changed paths (every one is a 'none' row in parts.map)"
    echo
    echo "== summary: 0 ok, 0 skipped, 0 failed"
    exit 0
  fi
  echo "== parts: ${SELECTED[*]}"
  RUN_LOGS="$(mktemp -d)"
  trap 'rm -rf "$RUN_LOGS"' EXIT
  T_PASS=0 T_SKIP=0 T_FAIL=0
  declare -a T_ROWS=() T_FAILS=()
  _child_args=()
  [ "$BROWSER" -eq 0 ] && _child_args+=(--no-browser)
  for _p in "${SELECTED[@]}"; do
    echo
    echo "######## part: $_p"
    _start=$SECONDS
    "$HERE/run.sh" "${_child_args[@]}" --part "$_p" 2>&1 | tee "$RUN_LOGS/$_p.log"
    _rc="${PIPESTATUS[0]}"
    _wall=$((SECONDS - _start))
    _sum="$(sed -n 's/^== summary: \([0-9]*\) ok, \([0-9]*\) skipped, \([0-9]*\) failed$/\1 \2 \3/p' "$RUN_LOGS/$_p.log" | tail -1)"
    if [ -z "$_sum" ]; then
      # A part that died before its summary (a collector that never came up)
      # asserted an unknown amount; it is a failure, named, never a zero.
      _sum="0 0 1"
      T_FAILS+=("[$_p] the part exited $_rc before its summary line")
    else
      while IFS= read -r _f; do T_FAILS+=("[$_p] $_f"); done \
        < <(sed -n 's/^  failed: //p' "$RUN_LOGS/$_p.log")
      # A summary that reports no failure over a non-zero exit is still red.
      if [ "$_rc" -ne 0 ] && [ "${_sum##* }" = 0 ]; then
        _sum="${_sum% *} 1"; T_FAILS+=("[$_p] the part exited $_rc with no failure in its summary")
      fi
    fi
    read -r _ok _sk _fl <<<"$_sum"
    T_PASS=$((T_PASS + _ok)) T_SKIP=$((T_SKIP + _sk)) T_FAIL=$((T_FAIL + _fl))
    T_ROWS+=("$(printf '  %-10s %5d ok %3d skipped %3d failed   %s' "$_p" "$_ok" "$_sk" "$_fl" "$(fmt_wall "$_wall")")")
  done
  echo
  echo "== parts, with wall time"
  printf '%s\n' "${T_ROWS[@]}"
  echo
  echo "== summary: $T_PASS ok, $T_SKIP skipped, $T_FAIL failed"
  if [ "$T_FAIL" -gt 0 ]; then
    printf '  failed: %s\n' "${T_FAILS[@]}"
    exit 1
  fi
  exit 0
fi
is_part "$PART" || die2 "no part '$PART' (${PARTS_ALL[*]})"
# One part: this process (supervised above, so whatever the part starts dies
# with it) becomes the part's own script, test/parts/<part>.sh (#1066). Each
# part is its own entry, so `shellcheck -x` on one follows only that part's
# modules, and CI's `run.sh --part X` is unchanged.
_part_args=()
[ "$BROWSER" -eq 0 ] && _part_args+=(--no-browser)
exec "$HERE/parts/$PART.sh" "${_part_args[@]}"
