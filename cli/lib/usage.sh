# cli/lib/usage.sh — the host's store, read and filled: crew usage and crew
# drain.
# Sourced by cli/crew; no module runs on its own (#1058).
# shellcheck shell=bash


# crew status — no argument: the whole crew as a table, one roster member
# per row, with auth problems FLAGGED (an unauthenticated member fails
# loudly in its own duty.log every tick; this is the host-side view of the
# same fact). With a box name: the detailed view.
# --- the host's store (#758) -------------------------------------------------
#
# fleet-floor/server/floor/store.py holds the schema and every reader; these
# are the CLI's doors to it. Nothing here asks a box anything: `crew drain`
# is the one verb that does, through bxn, and what it pulls is landed by the
# same ingest the floor's collector runs on every poll.
store_file() { printf '%s\n' "${CREW_FLOOR_STORE:-$CONFIG_DIR/store/fleet.sqlite}"; }
store_py() {
  CREW_CONFIG_DIR="$CONFIG_DIR" python3 "$CREW_ROOT/fleet-floor/server/floor/store.py" "$@"
}
# store_init — create the store if absent. Reports and never refuses: a host
# without python3 converges its fleet exactly as before, with no store.
store_init() {
  if ! command -v python3 >/dev/null 2>&1; then
    echo "up: no python3 on this host — the fleet store is not created" >&2
    return 0
  fi
  store_py init >/dev/null 2>&1 \
    || echo "up: WARNING — could not create the fleet store at $(store_file)" >&2
  return 0
}
# stored_note NAME [--brief] — the store's reading of a box, labelled
# `stored` on every line, or nothing. Never creates the store (`crew up`
# does) and never asks the box: this is what `crew status` prints for a box
# that did not answer, so the operator reads the last pull rather than a dash.
stored_note() {
  local name="$1"; shift
  [ -f "$(store_file)" ] || return 0
  command -v python3 >/dev/null 2>&1 || return 0
  store_py status --box "$name" "$@" 2>/dev/null || true
}

# memory_held_of NAME — when the store's hold on this member's memory was set
# (a reset's write-back owed), or nothing (#763 round 7).
memory_held_of() {
  [ -f "$(store_file)" ] || return 0
  command -v python3 >/dev/null 2>&1 || return 0
  store_py memory-held --box "$1" 2>/dev/null | head -1 || true
}

cmd_usage() {
  local since="24h" by="member" json=0
  while [ $# -gt 0 ]; do
    case "$1" in
      --json) json=1; shift ;;
      --since) need_value "$@"; since="$2"; shift 2 ;;
      --by)    need_value "$@"; by="$2";    shift 2 ;;
      -h|--help) show_help usage; return 0 ;;
      *) usage_error "crew usage: unknown option '$1' (usage: $(synopsis_of usage))" ;;
    esac
  done
  [[ "$since" =~ ^[0-9]+[hd]$ ]] || usage_error "crew usage: --since takes <n>h or <n>d, e.g. 24h or 7d"
  case "$by" in member|pool|kind) ;; *) usage_error "crew usage: --by must be member, pool or kind" ;; esac
  command -v python3 >/dev/null 2>&1 \
    || die "python3 is required for 'crew usage' (stdlib only, nothing to install)"
  # --json (#944): the whole host — every fleet's store — in one answer, 24 h
  # and 7 d, by fleet, member, kind and account, with each account's limit
  # history and the sessions that died at launch. The floor and the sentinel
  # read this; --since and --by shape the table only.
  if [ "$json" -eq 1 ]; then
    local -a stores=() ; local id dir
    while IFS=$'\t' read -r id dir; do
      [ -n "$dir" ] && [ -f "$dir/store/fleet.sqlite" ] && stores+=(--store "$id=$dir/store/fleet.sqlite")
    done < <(sched_fleets)
    store_py spend "${stores[@]}"
    return 0
  fi
  # The store alone, deliberately: no `need_box`, no exec. A fleet that is
  # entirely off still has a bill.
  [ -f "$(store_file)" ] \
    || die "no store at $(store_file) yet — 'crew up' creates it; the floor's collector and 'crew drain' fill it"
  echo "usage — from the host's store, no box asked ($(store_file))"
  store_py usage --since "$since" --by "$by"
}

cmd_drain() {
  max_args drain 1 "$@"
  need_box
  local b="${1:-}"
  [ -n "$b" ] || usage_error "usage: $(synopsis_of drain)"
  # A write to the host: the same refusal every mutating verb makes under the
  # shipped examples (#216).
  require_operator_config "crew drain"
  command -v python3 >/dev/null 2>&1 \
    || die "python3 is required for 'crew drain' (stdlib only, nothing to install)"
  box_exists "$b" || die "no box named '$b' — 'crew status' lists the roster"
  local agent role _from record rc=0
  read -r agent role _from <<<"$(roster_line "$b")"
  # Full mode from line 1: a drain is the WHOLE file, not the tail. It runs
  # before a stop, and what a cadence pull already landed is refused by the
  # store's keys rather than skipped by this verb — the one case where
  # reading twice is cheaper than being wrong about where the last read ended.
  # Through bxn, so the exec is the one call site it has always been; the
  # agent profile probe.sh accepts on stdin is not needed to read files.
  # CREW_DRAIN_HOLD=1, a drain right before a stop (#993 r2): the probe takes
  # the box's duty lock first and keeps it until the stop ends the guest.
  # The hold outlives the fresh window by a minute, and the drain is stamped
  # at its START: a stop inside the window always finds the lock still held.
  local t0; t0="$(date +%s)"
  record="$(bxn "$b" "export PROBE_FULL=1 PROBE_LOG_FROM=1${CREW_DRAIN_HOLD:+ PROBE_HOLD_LOCK=1 PROBE_HOLD_S=$((SLEEP_CLEAN_DRAIN_S + 60))}
$(cat "$CREW_ROOT/fleet-floor/server/probe.sh")" 2>/dev/null | tr -d '\r')" || rc=$?
  if [ "$rc" -ne 0 ] || [ -z "$record" ]; then
    [ -z "${CREW_DRAIN_HOLD:-}" ] || drain_hold_release "$b"
    store_py fail --box "$b" --note "drain: box did not answer" >/dev/null 2>&1 || true
    die "drain: $b did not answer — nothing pulled; the store keeps what it had"
  fi
  local -a ident=()
  [ -z "$agent" ] || ident+=(--agent "$agent")
  [ -z "$role" ]  || ident+=(--roles "$role")
  if ! printf '%s\n' "$record" | store_py ingest --box "$b" "${ident[@]}"; then
    # A held lock for a stop that will not come (#993 r3).
    [ -z "${CREW_DRAIN_HOLD:-}" ] || drain_hold_release "$b"
    return 1
  fi
  # What a deep sleep needs to know of it (#993): when it began, whether any
  # work was held nowhere else, and whether it holds the duty lock.
  sleep_note_drain "$b" "$(sed -n 's/^::dirtytrees //p' <<<"$record" | head -1)" \
    "$(sed -n 's/^::lockheld //p' <<<"$record" | head -1)" "$t0" || true
}

# drain_hold_release BOX — a drain that held the duty lock for a stop that
# is not coming: the guest's holder goes, and its duties run again.
drain_hold_release() {
  bxn "$1" "$(sleep_hold_release_sh)" </dev/null >/dev/null 2>&1 || true
}

# The last command is the status source returns, under set -e (#1058).
:
