# cli/lib/members.sh — a member's lifecycle: its size and crew resize, stop,
# start, pause, resume and unhire.
# Sourced by cli/crew; no module runs on its own (#1058).
# shellcheck shell=bash


# --- a member's box size (#922) -----------------------------------------------
#
# member_size_want BOX — "cpu memory disk source": the size BOX's roster line
# asks (its size= token), else its role's default. source is `line` or
# `role`. Returns 1 for a box not on the roster or a token that is no size.
member_size_want() {
  local box="$1" line agent role _rest token
  line="$(roster_line "$box")"
  [ -n "$line" ] || return 1
  read -r agent role _rest <<<"$line"
  token="$(roster_size_of "$ROSTER" "$box")"
  if [ -n "$token" ]; then
    printf '%s line\n' "$(size_resolve "$token")" | grep -v '^ line$' || return 1
  else
    printf '%s role\n' "$(size_role_default "$ROLES_DIR" "$role")" | grep -v '^ role$' || return 1
  fi
}

# size_carried BOX — "cpu memory disk" the instance carries, "?" per unread figure.
size_carried() { box_size_fields "$1" | tr '\t' ' '; }

# size_converge_stopped BOX — on a STOPPED roster member whose box carries a
# different size than its line asks, apply the line's size and say what
# landed. Never shrinks a disk (no local storage driver can): that figure is
# left and said. Quiet when nothing differs; 1 when a figure did not land.
size_converge_stopped() {
  local box="$1" want carried wc wm wd cc cm cd _src out rc=0
  want="$(member_size_want "$box" 2>/dev/null)" || return 0
  read -r wc wm wd _src <<<"$want"
  carried="$(size_carried "$box")"
  read -r cc cm cd <<<"$carried"
  size_same "$wc $wm $wd" "$carried" && return 0
  if [ "$cd" != '?' ] && [ "$(size_bytes "$wd")" -lt "$(size_bytes "$cd" 2>/dev/null || echo 0)" ]; then
    echo "  $box: its line asks a $wd disk, smaller than the $cd it carries — a disk is never shrunk; it keeps $cd (for a smaller box, mint a smaller box)"
    wd="$cd"
  fi
  echo "  $box: applying the size its line asks — $wc cpu / $wm / $wd (it carried $cc cpu / $cm / $cd)"
  out="$(size_apply "$box" "$wc" "$wm" "$wd")" || rc=1
  [ -z "$out" ] || printf '%s\n' "$out"
  read -r cc cm cd <<<"$(size_carried "$box")"
  echo "  $box: now carries $cc cpu / $cm / $cd"
  return "$rc"
}

cmd_resize() {
  local box="" size="" cpu="" mem="" disk="" restart=0 dry=0 force=0 force_hours="$RESTART_FORCE_AFTER_HOURS"
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --size) need_value "$@"; size="$2"; shift 2 ;;
      --cpu) need_value "$@"; cpu="$2"; shift 2 ;;
      --memory) need_value "$@"; mem="$2"; shift 2 ;;
      --disk) need_value "$@"; disk="$2"; shift 2 ;;
      --restart) restart=1; shift ;;
      --force-after) need_value "$@"; force_hours="$2"; shift 2 ;;
      --force) force=1; shift ;;
      --dry-run) dry=1; shift ;;
      --*) usage_error "unknown argument '$1' (usage: $(synopsis_of resize))" ;;
      *) [ -z "$box" ] || usage_error "usage: $(synopsis_of resize)"; box="$1"; shift ;;
    esac
  done
  [ -n "$box" ] || usage_error "usage: $(synopsis_of resize)"
  case "$size" in ''|default|s|m|l|xl) ;; *) usage_error "--size is s, m, l, xl or default (the role's), not '$size'" ;; esac
  [ -z "$cpu" ] || size_valid_cpu "$cpu" || usage_error "--cpu is a whole number of CPUs, not '$cpu'"
  [ -z "$mem" ] || size_valid_amount "$mem" || usage_error "--memory is an amount like 12GiB (MiB, GiB or TiB), not '$mem'"
  [ -z "$disk" ] || size_valid_amount "$disk" || usage_error "--disk is an amount like 80GiB (MiB, GiB or TiB), not '$disk'"
  case "$force_hours" in ''|*[!0-9]*) usage_error "--force-after requires a positive whole number of hours" ;; esac
  need_box
  [ -f "$ROSTER" ] || die "no roster at $ROSTER"
  require_operator_config "crew resize"
  local line agent role _rest
  line="$(roster_line "$box")"
  [ -n "$line" ] || die "$box is not on the roster ($ROSTER) — a box off the roster is resized with box itself: box incus $box -- config set {} limits.memory <size>"
  # shellcheck disable=SC2034  # agent only holds its field's place
  read -r agent role _rest <<<"$line"
  local want wc wm wd src rolesize tc tm td spec exists=0 state=absent carried cc cm cd
  want="$(member_size_want "$box")" || die "$box: its roster line's size=$(roster_size_of "$ROSTER" "$box") is not a size (s, m, l, xl, or <cpu>/<memory>/<disk>)"
  read -r wc wm wd src <<<"$want"
  rolesize="$(size_role_default "$ROLES_DIR" "$role")"
  if box_exists "$box"; then
    exists=1; state="$(box_state "$box")"
    carried="$(size_carried "$box")"; read -r cc cm cd <<<"$carried"
  fi
  # No change asked: the reading, and the way to make one.
  if [ -z "$size$cpu$mem$disk" ]; then
    echo "$box: its line asks $wc cpu / $wm / $wd ($([ "$src" = line ] && echo "size=$(roster_size_of "$ROSTER" "$box")" || echo "the $role role's default"))"
    if [ "$exists" -eq 1 ]; then
      echo "$box: the box carries $cc cpu / $cm / $cd, and is $state$(size_same "$carried" "$wc $wm $wd" || echo " — the line's size is PENDING until its next restart")"
    else
      echo "$box: no box yet — crew new mints it at the line's size"
    fi
    echo "change it: crew resize $box --size s|m|l|xl|default  or  --cpu <n> --memory <size> --disk <size>   (crew host shows the room)"
    return 0
  fi
  # The target: a preset, the role's default, or the current line's size;
  # then any figure named on its own, over it.
  case "$size" in
    '') read -r tc tm td <<<"$wc $wm $wd" ;;
    default) read -r tc tm td <<<"$rolesize" ;;
    *) read -r tc tm td <<<"$(size_preset "$size")" ;;
  esac
  [ -z "$cpu" ] || tc="$cpu"; [ -z "$mem" ] || tm="$mem"; [ -z "$disk" ] || td="$disk"
  if [ "$size" = default ] && [ -z "$cpu$mem$disk" ]; then spec=""; else spec="$(size_spec_of "$tc" "$tm" "$td")"; fi
  # A disk is never shrunk: refused before anything moves.
  if [ "$exists" -eq 1 ] && [ "$cd" != '?' ] && [ "$(size_bytes "$td")" -lt "$(size_bytes "$cd" 2>/dev/null || echo 0)" ]; then
    die "$box carries a $cd disk and $td is smaller — no local storage driver shrinks a root disk. For a smaller box, mint a smaller box (crew new); a larger --disk, or none, is fine"
  fi
  # The room. Memory is weighed against the boxes that will be running; a
  # CPU count or a disk past the host's whole is refused; --force overrides.
  # shellcheck disable=SC2034  # pool is declared and never read, as on main
  local cpus mt rows rm=0 b st c m d after pool pt pu pn refuse=""
  cpus="$(host_cpus)"; mt="$(host_mem_bytes total)"
  rows="$(host_report_tsv)"
  while
    # shellcheck disable=SC2034  # c and d only hold their fields' places
    IFS=$'\t' read -r b st c m d _rest
  do
    if [ -z "$b" ] || [ "$b" = "$box" ] || [ "$st" != running ]; then continue; fi
    rm=$((rm + $(size_bytes "$m" 2>/dev/null || echo 0)))
  done <<<"$rows"
  # before: what the running boxes are allotted now (this one counted only if
  # it runs). A resize is refused on memory only when it ADDS to that and the
  # sum passes the host: on a host already overcommitted (the drill VM is, by
  # design) a resize that adds none — cpu, disk, or less memory — is not the
  # one to refuse.
  local before="$rm"
  [ "$state" != running ] || before=$((rm + $(size_bytes "$cm" 2>/dev/null || echo 0)))
  after="$rm"
  if [ "$state" = running ] || [ "$restart" -eq 1 ]; then after=$((rm + $(size_bytes "$tm"))); fi
  # shellcheck disable=SC2034  # pn only holds its field's place
  read -r pt pu pn <<<"$(host_pool_bytes)"
  [ "$cpus" -eq 0 ] || [ "$tc" -le "$cpus" ] || refuse="$refuse cpu $tc is more than the host's $cpus;"
  [ "$mt" -eq 0 ] || [ "$after" -le "$mt" ] || [ "$after" -le "$before" ] \
    || refuse="$refuse the running boxes would be allotted $(size_human "$after") of memory against the host's $(size_human "$mt");"
  [ -z "$pt" ] || [ "$(size_bytes "$td")" -le "$pt" ] || refuse="$refuse a $td disk is more than the whole $(size_human "$pt") pool;"
  echo "resize $box: $tc cpu / $tm / $td  (its line asked $wc cpu / $wm / $wd$([ "$src" = role ] && echo ", the $role role's default"))"
  if [ "$exists" -eq 1 ]; then echo "  the box carries $cc cpu / $cm / $cd and is $state"; else echo "  no box yet"; fi
  echo "  the host: $cpus cpu · memory $(size_human "$mt"), $(size_human "$after") of it allotted to running boxes after this$( [ -n "$pt" ] && echo " · pool $(size_human "$pt") ($(size_human "$pu") used)")"
  if [ -n "$refuse" ]; then
    if [ "$force" -eq 1 ]; then echo "  OVER THE HOST, applied anyway (--force):$refuse"
    else die "refused, nothing written:$refuse — crew host shows the room; --force applies it anyway"; fi
  fi
  if [ "$dry" -eq 1 ]; then
    echo "  dry run: the line would read $([ -n "$spec" ] && echo "size=$spec" || echo "no size= (the $role role's default)"); nothing written"
    return 0
  fi
  fleetconf_with_lock "$CONFIG_DIR" size_roster_set "$ROSTER" "$box" "$spec" || die "$(fleetconf_failed $? "could not write $box's line in $ROSTER")"
  echo "  its line now reads $([ -n "$spec" ] && echo "size=$spec" || echo "no size= (the $role role's default)")"
  if [ "$exists" -eq 0 ]; then
    echo "  crew new $box (or crew up) mints it at that size"; return 0
  fi
  if size_same "$carried" "$tc $tm $td"; then
    echo "  the box already carries it — nothing to apply"; return 0
  fi
  if [ "$state" = stopped ]; then
    # Under the host maintenance lock, like the restart below: the host tick
    # must not start the box halfway through its three figures.
    host_job resize size_converge_stopped "$box" || return 1
    echo "  applied; it takes effect when the box next starts"
    return 0
  fi
  if [ "$restart" -eq 0 ]; then
    echo "  PENDING: $box is $state, and a VM's size is only changed stopped. It applies at its next restart:"
    echo "    crew resize $box --restart    (a graceful restart: it waits for the box's duty run to end)"
    echo "    crew restart $box             (the same restart)"
    return 0
  fi
  echo "  restarting $box gracefully to apply it (a running duty finishes first; after ${force_hours}h it is ended)"
  local force_seconds=$((10#$force_hours * 3600)) rc=0
  RESTART_ALL=0 host_job restart restart_run "$force_seconds" "$force_hours" "$box" || rc=$?
  read -r cc cm cd <<<"$(size_carried "$box")"
  echo "$box: carries $cc cpu / $cm / $cd"
  if [ "$rc" -eq 0 ] && size_same "$cc $cm $cd" "$tc $tm $td"; then
    local fs
    fs="$(bxn "$box" 'df -B1 --output=size / | tail -1' 2>/dev/null | tr -dc '0-9')" || fs=""
    if [ -n "$fs" ] && [ "$fs" -lt $(( $(size_bytes "$td") * 9 / 10 )) ]; then
      echo "  note: the guest's root filesystem reads $(size_human "$fs") of the $td disk — it has not grown into it yet. Grow it from inside the box as root (growpart and resize2fs), or it may grow on a later boot"
    fi
  fi
  return "$rc"
}

# --- a member's lifecycle: stop / start / pause / resume / unhire (#898) -------
# What the operator wants of a member is its INTENT (shared/lib/host/intent.sh),
# kept on the host and obeyed by the host tick, which never starts a member
# that is not on duty:
#
#   stop    held off, keeping its claims. Graceful by default: it finishes the
#           run it is in (`stopping`), then the box is drained and stopped;
#           --force ends the session now. Only `crew start` lifts it.
#   pause   frozen in place (`incus pause`): the session is held exactly where
#           it was, for as long as the operator likes, and `crew resume`
#           continues it. A frozen box keeps its memory, so it counts against
#           the running cap; a freeze does not survive a host restart (the
#           member then reads stopped, and says so).
#   unhire  off duty: its claims go back to the board, its cron is disarmed,
#           the box is stopped and kept; --logout also removes its logins.
#           `crew hire` puts it back on duty.
#
# Before #898 `crew pause` was the hold `crew stop` is now; a member paused
# that way reads as stopped, and `crew resume` on it lifts it as Start does.

member_guard() { # VERB BOX
  [ -n "${2:-}" ] || usage_error "usage: $(synopsis_of "$1")"
  need_box
  require_operator_config "crew $1"
  box_exists "$2" || die "no box named '$2' — 'crew status' lists the roster"
  # The tick's own knobs (HOST_TICK_READY_S, the label names): a start here
  # waits for the guest as the tick's start does.
  tick_conf_knobs
}

# member_freeze_argv / member_thaw_argv BOX — box's own incus passthrough, the
# instance resolved and tag-checked by box (heavy-duty/box `box incus`).
member_freeze() { box incus "$1" -- pause </dev/null; }
member_thaw()   { box incus "$1" -- start </dev/null; }
member_kill()   { box incus "$1" -- stop --force </dev/null; }

# member_stop_now BOX — drain to the store, then stop gracefully. A graceful
# stop NEVER escalates on its own (#486 D1): a box that will not stop is said
# so, and the operator's Force stop is the way to end it.
member_stop_now() {
  local b="$1" drained=1
  ( CREW_DRAIN_HOLD=1 cmd_drain "$b" ) >/dev/null 2>&1 || drained=0
  [ "$drained" -eq 1 ] || echo "  $b: its evidence could not be drained first — the store keeps what it had"
  if box down "$b" </dev/null >/dev/null 2>&1; then
    sleep_note_stop "$b" "$drained"
    echo "  $b: stopped"
  else
    [ "$drained" -eq 0 ] || drain_hold_release "$b"
    echo "  $b: stop FAILED — it did not stop gracefully; 'crew stop $b --force' ends it"; return 1
  fi
}

# member_apply_logouts BOX — the removals asked while the box was off reach it
# now, before anything runs on it.
member_apply_logouts() {
  local b="$1" svc out
  for svc in $(logout_owed "$b"); do
    if out="$(bxpipe "$b" "$(host_credentials_remove_sh)" "$svc"$'\n' 2>&1)"; then
      logout_mark "$b" "$svc" applied
      pool_forget_delivered "$b" "$svc"
      echo "  $b: $(printf '%s\n' "$out" | tail -1)"
    else
      echo "  $b: the $svc login removal owed to it did not apply: $(printf '%s\n' "$out" | tail -1)"
    fi
  done
}

# member_bring_up BOX — start a stopped box and make it the member it was:
# its crontab live again (a hold commented it), owed removals, rotated pool
# entries, its fleet definition. No session is started: the tick, or its own
# cron, does that when there is work.
member_bring_up() { # BOX [operator]
  local b="$1" op="${2:-}" st
  st="$(box_state "$b")"
  case "$st" in
    frozen) member_thaw "$b" || { echo "  $b: it was frozen, and the thaw FAILED"; return 1; } ;;
    stopped)
      if sleep_diverged "$b"; then
        echo "  $b: REFUSED — its last wake from deep sleep found it had run without its memory; crew disk restore-superseded $b wakes it with the store's"
        return 1
      fi
      # The disk guard (#993): on duty, but not started past the critical
      # mark — the host tick starts it once the pool is back under.
      if ! disk_growth_gate "$b" "it is not started now"; then
        echo "  $b: on duty; the host tick starts it once the pool is back under"
        return 0
      fi
      sched_start_note "$b"
      # Under the box's sleep lock, as the tick's admission starts it (#993).
      sleep_lock "$b" "${SLEEP_START_LOCK_WAIT_S:-120}" || { echo "  $b: not started — a deep sleep of it is in progress; try again in a minute"; return 1; }
      box start "$b" </dev/null || { sleep_unlock; echo "  $b: start FAILED"; return 1; }
      sleep_unlock
      if ! tick_box_ready "$b" "$HOST_TICK_READY_S"; then
        # One that owes a re-stage is not left up half-made (#1028 F3): its
        # crontab may be live, unstaged. Any other is left as on main.
        if restage_owed "$b"; then
          box down "$b" </dev/null >/dev/null 2>&1 || true
          echo "  $b: started, but its guest did not answer within ${HOST_TICK_READY_S}s — taken down again: it owes a re-stage"
        else
          echo "  $b: started, but its guest did not answer within ${HOST_TICK_READY_S}s"
        fi
        return 1
      fi ;;
  esac
  # A deep sleeper (#993): its memory back before its first duty.
  sleep_wake_finish "$b" || return 1
  # Re-staged before its crontab is live (#1014): owed, through the gate
  # (the operator's crew start goes ahead when it fails, said).
  # defer (crew hire): the install comes first, and the hire's own gate after.
  local staged=0
  if [ "$op" = defer ] && restage_owed "$b"; then
    staged=1
  elif [ "$op" = defer ]; then
    :
  elif restage_owed "$b"; then
    member_restage_gate "$b" "$op" || return 1
    staged=1
  fi
  member_apply_logouts "$b"
  # Its task orders staged before its crontab is live (#1013) — a deep
  # sleeper's disk holds its checkpoint's copy — and a park or cancel under
  # way keeps the crontab paused until it is finished. (crew hire defers it:
  # the install comes first, and the hire arms it.)
  if [ "$op" != defer ] || ! restage_owed "$b"; then
    task_cron_arm "$b" || true
  fi
  pool_fanout "$b" stale "start" || true
  [ "$staged" -eq 1 ] || tick_restage "$b" || true
}

cmd_stop() {
  local b="" force=0 st intent
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --force) force=1; shift ;;
      -*) usage_error "unknown argument '$1' (usage: $(synopsis_of stop))" ;;
      *) [ -z "$b" ] || usage_error "usage: $(synopsis_of stop)"; b="$1"; shift ;;
    esac
  done
  member_guard stop "$b"
  intent="$(intent_of "$b")"
  [ "$intent" != off-duty ] || { echo "  $b: off duty already — its box is kept stopped; crew hire $b puts it back"; return 0; }
  st="$(box_state "$b")"
  if [ "$force" -eq 1 ] && { [ "$st" = running ] || [ "$st" = frozen ]; }; then
    # Force is what was asked for: the session ends where it stands, and
    # nothing is exec'd into the box first — a box that needs forcing may be
    # one that answers nothing (#486). Only `incus stop --force`.
    intent_set "$b" stopped || die "could not write $b's intent"
    if ! member_kill "$b" >/dev/null 2>&1; then
      echo "  $b: force stop FAILED (box incus $b -- stop --force) — it stays held"; return 1
    fi
    echo "  $b: stopped (force) — its session ended where it stood. Held: the host tick will not start it until 'crew start $b'. Its claims stay its own."
    return 0
  fi
  if [ "$st" = frozen ]; then
    # A paused member is thawed first, so it finishes its run like any other:
    # a graceful stop never becomes a kill on its own (#486 D1).
    member_thaw "$b" >/dev/null 2>&1 || { echo "  $b: it is paused and could not be thawed to stop gracefully — 'crew stop $b --force' ends it"; return 1; }
    st=running
  fi
  case "$st" in
    running)
      intent_set "$b" stopped stopping || die "could not write $b's intent"
      bxn "$b" "$(host_pause_sh)" >/dev/null 2>&1 || echo "  $b: its own crontab could not be commented — held on the host regardless"
      local pstate _age
      read -r pstate _age <<<"$(drain_probe "$b")"
      if [ "$pstate" = idle ]; then
        if member_stop_now "$b"; then intent_set "$b" stopped; else return 1; fi
        echo "  $b: held — the host tick will not start it until 'crew start $b'. Its claims stay its own."
      else
        echo "  $b: stopping — it finishes the run it is in ($pstate), then the host tick drains and stops it; --force ends it now. Held until 'crew start $b'."
      fi ;;
    *)
      intent_set "$b" stopped || die "could not write $b's intent"
      echo "  $b: held ($st) — the host tick will not start it until 'crew start $b'. Its claims stay its own." ;;
  esac
}

cmd_start() {
  max_args start 1 "$@"
  local b="${1:-}"
  member_guard start "$b"
  case "$(intent_of "$b")" in
    off-duty) die "$b is off duty — 'crew hire $b' puts it back on duty" ;;
  esac
  intent_clear "$b"
  # Start is the one verb back to full duty: it lifts no-new-claims too (#1013).
  local held_claims; held_claims="$(claims_hold_of "$b")"
  claims_hold_clear "$b"
  member_bring_up "$b" operator || { restage_owed_failed "$b" || intent_set "$b" stopped; echo "  $b: held again — it did not come up"; return 1; }
  [ -z "$held_claims" ] || echo "  $b: it claims new work again (the no-new-claims hold is lifted)"
  echo "  $b: on duty — the host tick wakes it when its board has work"
}

cmd_pause() {
  max_args pause 1 "$@"
  local b="${1:-}" st
  member_guard pause "$b"
  case "$(intent_of "$b")" in
    paused) echo "  $b: paused already — 'crew resume $b' continues it"; return 0 ;;
    stopped|off-duty) die "$b is $(intent_of "$b") — there is no session to pause" ;;
  esac
  st="$(box_state "$b")"
  [ "$st" = running ] || die "$b is $st — only a running member can be paused (it is held exactly where it was)"
  intent_set "$b" paused || die "could not write $b's intent"
  if ! member_freeze "$b" >/dev/null 2>&1; then
    intent_clear "$b"
    die "$b could not be frozen (box incus $b -- pause) — nothing changed"
  fi
  echo "  $b: paused — frozen exactly where it was; 'crew resume $b' continues it, however long from now. It keeps its memory, so it counts against the running cap."
}

cmd_resume() {
  max_args resume 1 "$@"
  local b="${1:-}" st was_owed=0
  member_guard resume "$b"
  st="$(box_state "$b")"
  case "$(intent_of "$b")" in
    paused)
      # Through the gate (#1028 F2): owed, it is re-staged before it goes on
      # with its session; one that cannot be keeps its pause, its box down.
      if [ "$st" = frozen ]; then
        member_thaw "$b" >/dev/null 2>&1 || die "$b could not be thawed (box incus $b -- start) — it stays paused"
        ! restage_owed "$b" || was_owed=1
        member_restage_gate "$b" || return 1
        intent_clear "$b"
        [ "$was_owed" -eq 0 ] || task_cron_arm "$b" || true
        echo "  $b: resumed — its session continues where it was"
      elif [ "$st" = running ]; then
        ! restage_owed "$b" || was_owed=1
        member_restage_gate "$b" || return 1
        intent_clear "$b"
        [ "$was_owed" -eq 0 ] || task_cron_arm "$b" || true
        echo "  $b: resumed (it was already running)"
      elif restage_owed_failed "$b"; then
        # Its last resume could not re-stage it (#1028 r8 D): the box went
        # down, the pause kept. Said for what it is.
        echo "  $b: paused, and its box is down: its re-stage with the fleet's repository failed ($(restage_owed_reason "$b")) — fix that, then crew start $b"
        return 1
      elif restage_owed_tried "$b"; then
        # Its last resume's re-stage failed, but may pass (#1028 r9 4): the box
        # went down, the pause kept. Said, and tried again — its session is
        # gone with the box.
        echo "  $b: paused, and its box is down: its last re-stage with the fleet's repository failed ($(restage_owed_reason "$b")); its session did not survive — starting it again, re-staged"
        if ! member_bring_up "$b"; then
          if restage_owed_failed "$b"; then echo "  $b: still paused, its box down — fix that, then crew start $b"
          else echo "  $b: still paused, its box down — crew resume $b tries again"; fi
          return 1
        fi
        intent_clear "$b"
        # The disk guard's answer (member_bring_up rc 0, not started): on
        # duty, and the host tick starts it, re-staged, once there is room.
        if [ "$(box_state "$b")" != running ]; then
          echo "  $b: on duty — not started now (the disk guard); the host tick starts it, re-staged, once the pool is back under"
        else
          echo "  $b: on duty again — re-staged with its fleet's repository"
        fi
      else
        # The freeze is in the host's memory; a host restart drops it and the
        # box comes back stopped. Said, and held, rather than read as asleep.
        intent_set "$b" stopped
        echo "  $b: its frozen state did not survive (the box is $st — a host restart?); its session is gone. Held: 'crew start $b' brings it back on duty."
        return 1
      fi ;;
    stopped)
      echo "  $b: it is stopped, not paused — resuming it is Start"
      cmd_start "$b" ;;
    off-duty) die "$b is off duty — 'crew hire $b' puts it back on duty" ;;
    *)
      # A crontab a pre-#898 pause left commented, on a member on duty.
      if [ "$st" = running ]; then
        member_restage_gate "$b" || return 1
        local arc=0
        TASK_CRON_SAY=1 task_cron_arm "$b" || arc=$?
        case "$arc" in
          0) ;;
          1) return 1 ;;
          *) echo "  $b: its crontab did not take the resume"; return 1 ;;
        esac
      else
        echo "  $b: on duty and not paused — nothing to resume"
      fi ;;
  esac
}

# unhire_finish BOX — the half of an unhire that needs the box idle: claims
# back to the board, logins removed when asked, drained, stopped.
unhire_finish() {
  local b="$1" out rc=0 claimed ready
  claimed="$(tick_conf_value LABEL_CLAIMED)"; ready="$(tick_conf_value LABEL_READY)"
  out="$(bxpipe "$b" "$(host_release_claims_sh)" "$(production_registry; echo "--"; echo "${claimed:-claimed} ${ready:-ready}")"$'\n' 2>&1)" || rc=$?
  printf '%s\n' "$out" | sed "s/^/  $b: /" | sed "s/^  $b:   /  $b: /"
  [ "$rc" -eq 0 ] || echo "  $b: not every claim could be released — the ones above that say so still name it"
  # Read once, matched in the shell: `| grep -q` under pipefail reads a match
  # as a failure when grep's early exit SIGPIPEs the producer.
  local wants_logout=""
  case " $(intent_line "$b") " in *" logout "*) wants_logout=logout ;; esac
  if [ -n "$wants_logout" ]; then
    local svc
    for svc in gh agent tg; do
      logout_mark "$b" "$svc" owed
    done
    member_apply_logouts "$b"
  fi
  member_stop_now "$b" || return 1
  # Its claims went back above: no task order of it stands (#1013).
  task_forget "$b"
  intent_set "$b" off-duty "$wants_logout"
  # Off duty, it owes no re-stage (#1014): hire stages it afresh, and
  # records the epoch it takes (#1028 r9 2).
  restage_owed_clear "$b"
  restage_epoch_set "$b" ""
  echo "  $b: off duty — disarmed and stopped, the box kept; 'crew hire $b' puts it back"
}

cmd_unhire() {
  local b="" logout=0 st flags
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --logout) logout=1; shift ;;
      -*) usage_error "unknown argument '$1' (usage: $(synopsis_of unhire))" ;;
      *) [ -z "$b" ] || usage_error "usage: $(synopsis_of unhire)"; b="$1"; shift ;;
    esac
  done
  member_guard unhire "$b"
  if [ "$(intent_of "$b")" = off-duty ] && ! intent_stopping "$b"; then
    echo "  $b: off duty already — its box is kept stopped; 'crew hire $b' puts it back"
    [ "$logout" -eq 0 ] || echo "  $b: to remove its logins now: crew logout $b gh|agent|tg"
    return 0
  fi
  flags="stopping"; [ "$logout" -eq 0 ] || flags="$flags logout"
  # The intent FIRST: from here the host tick neither wakes it nor reads its
  # board for it.
  intent_set "$b" off-duty "$flags" || die "could not write $b's intent"
  st="$(box_state "$b")"
  case "$st" in
    frozen) member_thaw "$b" >/dev/null 2>&1 || die "$b is frozen and could not be thawed to hand back its claims" ;;
    stopped)
      # Not asked of the disk guard (#993), deliberately: unhiring helps a
      # full pool recover — the box is started once and then stopped.
      echo "  $b: starting it once, to hand back its claims as itself"
      box start "$b" </dev/null || die "$b could not be started — off duty on the host, but its claims still name it"
      tick_box_ready "$b" "$HOST_TICK_READY_S" || die "$b did not answer within ${HOST_TICK_READY_S}s — off duty on the host, but its claims still name it; re-run 'crew unhire $b'" ;;
    running) ;;
    *) intent_set "$b" off-duty "$([ "$logout" -eq 0 ] || echo logout)"
       echo "  $b: off duty ($st) — nothing to stop, and its claims could not be read from a box that is $st"; return 0 ;;
  esac
  bxn "$b" "$(host_pause_sh)" >/dev/null 2>&1 || echo "  $b: its own crontab could not be commented — off duty on the host regardless"
  local pstate _age
  read -r pstate _age <<<"$(drain_probe "$b")"
  if [ "$pstate" != idle ]; then
    echo "  $b: off duty — it finishes the run it is in ($pstate); then the host tick hands back its claims and stops it"
    return 0
  fi
  unhire_finish "$b"
}

# The last command is the status source returns, under set -e (#1058).
:
