# cli/lib/restart.sh — draining and cycling a box, the host maintenance job,
# crew restart and crew down.
# Sourced by cli/crew; no module runs on its own (#1058).
# shellcheck shell=bash


# drain_probe NAME — print `idle|busy|unreadable AGE_SECONDS`.
#
# The probe answers from the lock itself. `.duty.lock.since` only enriches a
# held result with its continuous age; it never gets to turn an unreadable
# lock into an idle one. Transport errors and a guest without flock therefore
# collapse in the safe direction: busy/unreadable, never permission to kill a
# session (#588 D3).
drain_probe() {
  local record
  # shellcheck disable=SC2016  # HOME/lock variables expand inside the box
  record="$(bxn "$1" '
    lock="$HOME/duty/.duty.lock"
    since="$HOME/duty/.duty.lock.since"
    command -v flock >/dev/null 2>&1 || { printf "unreadable -1\n"; exit 0; }
    '"$(wake_operator_probe_sh)"'
    rc=0
    flock -n "$lock" true >/dev/null 2>&1 || rc=$?
    if [ "$rc" -eq 0 ]; then printf "idle 0\n"; exit 0; fi
    if [ "$rc" -ne 1 ]; then printf "unreadable -1\n"; exit 0; fi
    age=-1
    if [ -r "$since" ]; then
      started="$(cat "$since" 2>/dev/null || echo)"
      now="$(date +%s 2>/dev/null || echo)"
      case "$started:$now" in
        *[!0-9:]*|:*) : ;;
        *)
          while [ "${started#0}" != "$started" ]; do started="${started#0}"; done
          while [ "${now#0}" != "$now" ]; do now="${now#0}"; done
          started="${started:-0}"; now="${now:-0}"
          # Validate decimal identity and ordering before Bash arithmetic: a
          # wrapped or future timestamp is no evidence of a continuous hold.
          if [ "${#started}" -le 19 ] && [ "${#now}" -le 19 ] \
             && { [ "${#started}" -lt 19 ] || [[ "$started" < 9223372036854775808 ]]; } \
             && { [ "${#now}" -lt 19 ] || [[ "$now" < 9223372036854775808 ]]; } \
             && { [ "${#started}" -lt "${#now}" ] \
                  || { [ "${#started}" -eq "${#now}" ] && [[ "$started" < "$now" || "$started" = "$now" ]]; }; }; then
            age=$((10#$now - 10#$started))
          fi
          ;;
      esac
    fi
    printf "busy %s\n" "$age"
  ' 2>/dev/null | head -1 | tr -d '\r' || true)"
  case "$record" in
    "idle "*|"busy "*|"unreadable "*) printf '%s\n' "$record" ;;
    *) printf 'unreadable -1\n' ;;
  esac
}

box_free_kb() {
  local free
  # shellcheck disable=SC2016  # TMPDIR expands inside the box
  free="$(bxn "$1" 'df -Pk "${TMPDIR:-/tmp}" 2>/dev/null | tail -1 | tr -s " " | cut -d" " -f4' \
    2>/dev/null | tr -d '\r' | tail -1 || true)"
  case "$free" in ''|*[!0-9]*) return 1 ;; *) printf '%s\n' "$free" ;; esac
}

wait_box_free_kb() {
  local name="$1" attempt=1 free
  while [ "$attempt" -le "$RESTART_READY_ATTEMPTS" ]; do
    if free="$(box_free_kb "$name")"; then
      printf '%s\n' "$free"
      return 0
    fi
    [ "$attempt" -eq "$RESTART_READY_ATTEMPTS" ] || sleep "$RESTART_READY_POLL_S"
    attempt=$((attempt + 1))
  done
  return 1
}

clear_stale_duty_snapshots() {
  # shellcheck disable=SC2016  # TMPDIR expands inside the box
  bxn "$1" '
    tmp="${TMPDIR:-/tmp}"
    find "$tmp" -maxdepth 1 -type f -name "duty-snapshot.*" -mmin +5 -delete
  ' >/dev/null 2>&1
}

cycle_box() {
  local name="$1" initial_state="$2" before="" after delta state
  # The disk guard (#993): a stopped box is not started past the critical
  # mark. A running one is cycled — its disk is already the pool's.
  if [ "$initial_state" = stopped ] && ! disk_growth_gate "$name" "it is not started"; then
    return 1
  fi
  # A deep sleeper is woken by crew start or the tick, never by a restart
  # that would not write its memory back (#993).
  if [ "$initial_state" = stopped ] && ! sleep_start_refusal "$name" "it is not restarted"; then
    return 1
  fi
  if [ "$initial_state" != stopped ]; then
    before="$(box_free_kb "$name")" || {
      echo "  restart FAILED on $name — could not read free space before stop"
      return 1
    }
    clear_stale_duty_snapshots "$name" || {
      echo "  restart FAILED on $name — could not clear stale duty snapshots"
      return 1
    }
    if ! box_down_settled "$name"; then
      echo "  restart FAILED on $name — stop command failed"
      return 1
    fi
    state="$(box_state "$name")"
    if [ "$state" != stopped ]; then
      echo "  restart FAILED on $name — stop did not take (state: $state); NOT starting"
      return 1
    fi
  fi
  # A size its line asks and the box does not carry is applied HERE, stopped,
  # before the start (#922). A failure is said and does not stop the restart:
  # the box comes back at the size it had.
  size_converge_stopped "$name" || true
  sched_start_note "$name"
  if ! box start "$name" </dev/null; then
    echo "  restart FAILED on $name — start command failed"
    return 1
  fi
  after="$(wait_box_free_kb "$name")" || {
    echo "  restart FAILED on $name — box started but its guest stayed unreachable after $RESTART_READY_ATTEMPTS probes; inspect with: $(box_shell_hint "$name")"
    return 1
  }
  # Owed a re-stage (#1014): made before it stays up on duty, or held.
  if ! member_restage_gate "$name"; then
    if restage_owed_failed "$name"; then echo "  restart of $name: held, not left running — see above"
    else echo "  restart of $name: not left running — its re-stage failed this time (above); its next start tries again"; fi
    return 1
  fi
  if [ "$initial_state" = stopped ]; then
    clear_stale_duty_snapshots "$name" || {
      echo "  restart FAILED on $name — started, but could not clear stale duty snapshots"
      return 1
    }
    after="$(box_free_kb "$name")" || {
      echo "  restart FAILED on $name — started, but could not read free space after cleanup"
      return 1
    }
    printf '  %s: started from stopped; /tmp filesystem free %s KiB (no pre-stop reading)\n' \
      "$name" "$after"
    return 0
  fi
  delta=$((after - before))
  printf '  %s: restarted; /tmp filesystem free %s → %s KiB (delta %+d KiB)\n' \
    "$name" "$before" "$after" "$delta"
}

# --- the host maintenance job (#590) ----------------------------------------
# `crew restart`, `crew tick` and `crew reset --all` are host-scheduled; everything
# below is what a caller with no terminal and nobody watching needs.
#
# THE EVIDENCE CONTRACT IS tick.sh's, ADOPTED RATHER THAN REINVENTED. That file
# guarantees exactly one line per boundary in one of three shapes so that
# "silence at a boundary means exactly one thing: cron itself is dead". The
# host side gets the same property:
#
#   <ts> restart run start          — the run began
#   <ts> restart run skipped: ...   — another host job holds the lock
#   <ts> restart run end: ...       — the run finished, whatever it did
#
# with the run's own per-box lines in between, raw, exactly as tick.sh puts its
# job's stdout in the same file. The one deliberate difference from tick.sh:
# the third shape is unconditional here rather than only on failure. tick.sh
# can leave success implicit because its job writes `duty run start` itself and
# a reader wants the exception; an unattended `reset --all` that refused every
# box is a fact somebody has to be able to read POSITIVELY, at the boundary,
# rather than infer from the absence of a complaint.
#
# The lock is taken by BOTH verbs and on every invocation, not only under cron.
# "A reset and a restart can never overlap" is not a property that can be
# conditional on how the caller was started: the operator who runs
# `crew restart claude-builder` by hand at 05:10 on a Sunday is the collision,
# and a lock that let them through would be decoration.
need_flock() {
  command -v flock >/dev/null ||
    die "the host maintenance lock needs 'flock' (util-linux) on PATH, and it is not there.
  crew restart and crew reset take that lock on every invocation so the two
  verbs can never overlap on one fleet. Running either without it is exactly
  the fail-open the lock exists to prevent, so this refuses rather than
  proceeding unlocked."
}

host_job_ts() { date -u '+%Y-%m-%dT%H:%M:%SZ'; }

# Rotation happens ONCE, before the run's first append — tick.sh's placement
# and its reason: rotating while an append is in flight lands that run's
# evidence in the old generation, which reads precisely like "cron is dead".
#
# WHICH MAKES IT THE HOLDER'S, AND ONLY THE HOLDER'S. Called before the lock is
# taken, this defeats its own reason: the caller does not yet know whether it is
# the invocation that will append, and a contender that renames the log splits
# the run already in flight across two generations — `tee -a` holds the INODE
# and keeps writing to `.1`, while host_job_log reopens BY NAME and puts the end
# boundary in the new file. The reader of one generation then sees a start with
# no end, which is the one shape D2 reserves for cron itself being dead. So this
# is called after flock -n succeeds and nowhere else. A contender appends its
# skip line to whatever generation is current — one line, complete in itself,
# belonging to no run — and rotates nothing.
host_job_rotate() {
  if [ -f "$HOST_JOB_LOG" ] &&
     [ "$(wc -c <"$HOST_JOB_LOG" 2>/dev/null || echo 0)" -gt "$HOST_JOB_LOG_MAX" ]; then
    mv "$HOST_JOB_LOG" "$HOST_JOB_LOG.1" 2>/dev/null || true
  fi
}

# Best-effort by construction. Evidence that can break the maintenance it
# records is worse than no evidence — tick.sh's vitals block makes the same
# trade for the same reason.
host_job_log() { # LINE
  printf '%s %s\n' "$(host_job_ts)" "$1" >>"$HOST_JOB_LOG" 2>/dev/null || true
}

# Who holds the lock, or an honest admission that we do not know. Never a
# guess: "held by reset" when the sidecar was unreadable would send an operator
# to look at a job that was not running.
host_job_holder() {
  local raw since verb pid age
  raw="$(cat "$HOST_JOB_LOCK.holder" 2>/dev/null || true)"
  read -r since verb pid <<<"$raw" || true
  case "$since" in
    ''|*[!0-9]*) echo "another crew host maintenance job (its holder record is missing or unreadable)"; return 0 ;;
  esac
  age=$(( $(date +%s) - since ))
  [ "$age" -ge 0 ] || age=0
  printf "'crew %s' (running %s, pid %s)\n" "${verb:-?}" "$(status_duration "$age")" "${pid:-?}"
}

host_job_status_word() { # RC
  case "$1" in
    0)                      echo "every selected box acted on" ;;
    "$EXIT_BOX_FAILED")     echo "a box FAILED or was REFUSED" ;;
    "$EXIT_SKIPPED_BUSY")   echo "some boxes SKIPPED busy" ;;
    "$EXIT_NOTHING_TO_DO")  echo "nothing to do" ;;
    2)                      echo "the invocation was rejected" ;;
    *)                      echo "an unexpected status" ;;
  esac
}

# host_job VERB RUNNER ARGS… — run RUNNER under the host lock, with the run's
# whole output on stdout AND in the log, and the boundary lines around it.
#
# Called AFTER each verb's own argument validation, deliberately: a typo'd flag
# must not take a fleet-wide lock, must not write a `run start` line, and must
# keep exiting 2 with nothing attempted.
host_job() { # VERB RUNNER ARGS...
  local verb="$1" runner="$2"; shift 2
  local rc=0 held lockfd
  need_flock
  mkdir -p "$HOST_STATE_DIR" 2>/dev/null ||
    die "cannot create the host maintenance state directory $HOST_STATE_DIR (the lock and the job log live there)"
  # An fd rather than `flock <file> <command>`: the lock has to be held across
  # the WHOLE run including its summary line, and an fd is released by the
  # process exiting, so no path out of here — die, a trap, a kill — can leak it
  # and wedge the next night's schedule.
  exec {lockfd}>>"$HOST_JOB_LOCK" ||
    die "cannot open the host maintenance lock at $HOST_JOB_LOCK"
  if ! flock -n "$lockfd"; then
    held="$(host_job_holder)"
    echo "$verb: SKIPPED — the host maintenance lock is held by $held; no box was touched"
    host_job_log "$verb run skipped: the host maintenance lock is held by $held"
    exec {lockfd}>&-
    # Nothing was attempted, so this is the nothing-to-do status and not the
    # skipped-busy one: #588's 3 means "a BOX was busy", and a cron mail that
    # could not tell "the fleet was working" from "the other job was working"
    # would send an operator to the wrong place.
    return "$EXIT_NOTHING_TO_DO"
  fi
  printf '%s %s %s\n' "$(date +%s)" "$verb" "$$" >"$HOST_JOB_LOCK.holder" 2>/dev/null || true
  # The holder's first act, and the only invocation entitled to it: from here
  # the whole record of this run — start, per-box output, end — is in one
  # generation, because nothing else can be appending under the lock.
  host_job_rotate
  host_job_log "$verb run start"
  # A PIPELINE, NOT `exec > >(tee …)`. Process substitution is asynchronous and
  # the shell can exit before tee has flushed, which loses the tail of the
  # output — the summary line, on exactly the run somebody opened the log for.
  # A pipeline's tee has exited before this returns, so the log is complete.
  #
  # `set +e` around it because the runner returning 1 or 3 is a REPORTED
  # outcome, not an error to abort on, and PIPESTATUS must be read before any
  # other command clobbers it (`|| true` here would).
  set +e
  "$runner" "$@" 2>&1 | tee -a "$HOST_JOB_LOG"
  rc=${PIPESTATUS[0]}
  set -e
  host_job_log "$verb run end: $(host_job_status_word "$rc") (exit $rc)"
  : >"$HOST_JOB_LOCK.holder" 2>/dev/null || true
  exec {lockfd}>&-
  return "$rc"
}

cmd_restart() {
  local all=0 force_hours="$RESTART_FORCE_AFTER_HOURS" force_seconds
  local -a named=() restart_targets=()
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --all) all=1; shift ;;
      --force-after) need_value "$@"; force_hours="$2"; shift 2 ;;
      --*) usage_error "unknown argument '$1' (usage: $(synopsis_of restart))" ;;
      *) named+=("$1"); shift ;;
    esac
  done
  case "$force_hours" in ''|*[!0-9]*) usage_error "--force-after requires a positive whole number of hours" ;; esac
  while [ "${force_hours#0}" != "$force_hours" ]; do force_hours="${force_hours#0}"; done
  [ -n "$force_hours" ] || usage_error "--force-after requires a positive whole number of hours"
  # Bash arithmetic is signed 64-bit on crew's supported hosts. Bound the
  # decimal string before conversion so neither base parsing nor multiplication
  # can wrap a safety threshold into permission to stop a live session.
  # shellcheck disable=SC2071  # equal-width decimal strings compare lexically
  if [ "${#force_hours}" -gt 16 ] \
     || { [ "${#force_hours}" -eq 16 ] && [[ "$force_hours" > 2562047788015215 ]]; }; then
    usage_error "--force-after is too large (maximum: 2562047788015215 hours)"
  fi
  force_seconds=$((10#$force_hours * 3600))
  if [ "$all" -eq 1 ] && [ "${#named[@]}" -ne 0 ]; then usage_error "usage: $(synopsis_of restart)"; fi
  if [ "$all" -eq 0 ] && [ "${#named[@]}" -eq 0 ]; then usage_error "usage: $(synopsis_of restart)"; fi
  need_box
  [ -f "$ROSTER" ] || die "no roster at $ROSTER"
  require_operator_config "crew restart"
  if [ "$all" -eq 1 ]; then mapfile -t restart_targets < <(roster_names); RESTART_ALL=1; else restart_targets=("${named[@]}"); RESTART_ALL=0; fi
  # The `+"${…[@]}"` guard, not a bare expansion: an --all over a roster whose
  # rows are all comments yields an EMPTY array, and that run must still reach
  # the log rather than dying on `set -u` before it can say it had nothing to
  # do. That is the case D2 names.
  host_job restart restart_run "$force_seconds" "$force_hours" \
    ${restart_targets[@]+"${restart_targets[@]}"}
}

restart_run() { # FORCE_SECONDS FORCE_HOURS TARGET...
  local force_seconds="$1" force_hours="$2"; shift 2
  local -a restart_targets=("$@")
  local name state age initial_state refreshed_state
  local restarted=0 skipped=0 failed=0 skipped_names="" failed_names=""
  if [ "${#restart_targets[@]}" -eq 0 ]; then
    echo "restart: no box selected — nothing to do"
    return "$EXIT_NOTHING_TO_DO"
  fi
  if [ -t 0 ]; then
    printf 'restart plan (%sh force-after):' "$force_hours"
    printf ' %s' "${restart_targets[@]}"
    printf '\n'
  fi
  for name in "${restart_targets[@]}"; do
    if ! box_exists "$name"; then
      echo "  $name: not present — restart FAILED"
      failed=$((failed + 1)); failed_names="${failed_names}${failed_names:+, }$name"
      continue
    fi
    initial_state="$(box_state "$name")"
    # Under --all the daily cycle is a cycle: a box the host tick stopped
    # stays stopped (the tick starts it when there is work), and a paused box
    # is left exactly as paused — neither is started with its cron live.
    if [ "${RESTART_ALL:-0}" -eq 1 ] && intent_held "$name"; then
      echo "  $name: $(intent_of "$name") by the operator — left alone"
      continue
    fi
    if [ "${RESTART_ALL:-0}" -eq 1 ] && [ "$initial_state" = stopped ]; then
      echo "  $name: stopped — left to the host tick, which starts it when there is work"
      continue
    fi
    if [ "$initial_state" = stopped ]; then
      echo "  $name: already stopped; starting"
    else
      read -r state age <<<"$(drain_probe "$name")"
      if [ "$state" = unreadable ]; then
        refreshed_state="$(box_state "$name")"
        if [ "$refreshed_state" = stopped ]; then
          initial_state=stopped
          echo "  $name: stopped before the drain completed; starting"
        fi
      fi
    fi
    if [ "$initial_state" != stopped ] && [ "$state" != idle ]; then
      if [ "$state" = busy ] && [[ "$age" =~ ^[0-9]+$ ]] \
         && [ "$age" -ge "$force_seconds" ]; then
        echo "  $name: duty lock held for $(status_duration "$age") — force-after reached; restarting"
      else
        if [[ "$age" =~ ^[0-9]+$ ]]; then
          echo "  $name: SKIPPED busy — duty lock held for $(status_duration "$age")"
        elif [ "$state" = busy ]; then
          echo "  $name: SKIPPED busy — duty lock age unavailable"
        else
          echo "  $name: SKIPPED busy — duty lock state unreadable"
        fi
        skipped=$((skipped + 1)); skipped_names="${skipped_names}${skipped_names:+, }$name"
        continue
      fi
    fi
    if cycle_box "$name" "$initial_state"; then restarted=$((restarted + 1))
    else failed=$((failed + 1)); failed_names="${failed_names}${failed_names:+, }$name"; fi
  done
  echo
  echo "restart: $restarted restarted, $skipped skipped-busy, $failed failed"
  [ -z "$skipped_names" ] || echo "  skipped: $skipped_names"
  [ -z "$failed_names" ] || echo "  failed: $failed_names"
  if [ "$failed" -ne 0 ]; then return "$EXIT_BOX_FAILED"; fi
  if [ "$skipped" -ne 0 ]; then return "$EXIT_SKIPPED_BUSY"; fi
}

box_supports_force_down() {
  local help
  help="$(box down --help 2>&1 || true)"
  grep -q -- '--force' <<<"$help"
}

cmd_down() {
  local force=0 name _rest state age failed=0 stopped=0 absent=0 waited=0 already_stopped stop_failed
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --force) force=1; shift ;;
      *) usage_error "unknown argument '$1' (usage: $(synopsis_of down))" ;;
    esac
  done
  need_box
  [ -f "$ROSTER" ] || die "no roster at $ROSTER"
  require_operator_config "crew down"
  if [ "$force" -eq 1 ] && ! box_supports_force_down; then
    # The NUMBER comes from the declaration (#679 D11); the DECISION does not
    # (#679 D14). This still refuses, and it still refuses on the CAPABILITY —
    # box_supports_force_down probes box's own help, because a version string
    # is a proxy a fork or a local build gets wrong. What moved into
    # platform.sh is the figure this sentence quotes, and nothing else.
    die "crew down --force requires box $CREW_PLATFORM_BOX_MIN or later (this host's box has no down --force)"
  fi
  while read -r name _rest; do
    stop_failed=0
    if ! box_exists "$name"; then
      echo "  $name: not present, skipping"
      absent=$((absent + 1))
      continue
    fi
    state="$(box_state "$name")"
    if [ "$state" = stopped ]; then
      echo "  $name: already stopped"
      stopped=$((stopped + 1))
      state=""
      continue
    fi
    if [ "$force" -eq 0 ]; then
      local announced=0
      already_stopped=0
      while :; do
        read -r state age <<<"$(drain_probe "$name")"
        [ "$state" = idle ] && break
        if [ "$state" = unreadable ] && [ "$(box_state "$name")" = stopped ]; then
          echo "  $name: stopped while waiting"
          stopped=$((stopped + 1))
          already_stopped=1
          break
        fi
        announced=1
        if [[ "$age" =~ ^[0-9]+$ ]]; then
          echo "  $name: waiting for duty lock held $(status_duration "$age"); use crew down --force to stop without draining"
        else
          echo "  $name: waiting because duty lock state is unreadable; use crew down --force to stop without draining"
        fi
        sleep "$RESTART_DRAIN_POLL_S"
      done
      waited=$((waited + announced))
      [ "$already_stopped" -eq 0 ] || { state=""; continue; }
    fi
    if [ "$force" -eq 1 ]; then
      # This roster loop reads through a FIFO; a stdin-inheriting box command
      # would drain later roster rows (#48).
      box down "$name" --force </dev/null || stop_failed=1
    else
      # This roster loop reads through a FIFO; a stdin-inheriting box command
      # would drain later roster rows (#48). Settled first (#839).
      box_down_settled "$name" </dev/null || stop_failed=1
    fi
    if [ "$stop_failed" -eq 0 ]; then state="$(box_state "$name")"; else state=""; fi
    if [ "$state" = stopped ]; then
      echo "  $name: stopped"
      stopped=$((stopped + 1))
    else
      if [ "$stop_failed" -eq 1 ]; then
        echo "  down FAILED on $name (stop command failed)"
      else
        echo "  down FAILED on $name${state:+ (state: $state)}"
      fi
      failed=$((failed + 1))
    fi
    state=""
  done < <(read_roster)
  echo
  echo "down: $stopped stopped, $waited waited, $absent absent, $failed failed"
  if [ "$failed" -ne 0 ]; then return 1; fi
  if [ "$waited" -ne 0 ]; then return 3; fi
}

# The last command is the status source returns, under set -e (#1058).
:
