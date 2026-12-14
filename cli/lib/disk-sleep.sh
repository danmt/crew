# cli/lib/disk-sleep.sh — crew disk, and a member's sleep and wake: the
# tick's sleep, evict and restore.
# Sourced by cli/crew; no module runs on its own (#1058).
# shellcheck shell=bash


# crew disk — the storage pool, its gap, every box's disk, and a trim now
# (#993). The reading and the guard are shared/lib/host/disk.sh.

cmd_disk() {
  local json=0 sub="${1:-}"
  case "$sub" in
    trim)
      shift
      need_box
      require_operator_config "crew disk trim"
      local -a trim_targets=()
      if [ "${1:-}" = --all ]; then
        [ "$#" -eq 1 ] || usage_error "usage: $(synopsis_of disk)"
        mapfile -t trim_targets < <(roster_names)
      else
        [ "$#" -gt 0 ] || usage_error "usage: $(synopsis_of disk)"
        trim_targets=("$@")
      fi
      local b rc=0
      for b in "${trim_targets[@]}"; do
        box_exists "$b" || { echo "  $b: no such box — not trimmed"; rc=1; continue; }
        if [ "$(box_state "$b")" != running ]; then echo "  $b: not running — a trim runs in the guest; skipped"; continue; fi
        disk_trim "$b" || rc=1
      done
      return "$rc" ;;
    release)
      # The escape hatch for a critical level held while the pool cannot be
      # read (#993): logged with who and when.
      shift
      [ "$#" -eq 0 ] || usage_error "usage: crew disk release"
      require_operator_config "crew disk release"
      disk_release "${CREW_ACTOR:-${SUDO_USER:-$(id -un)}}"
      return ;;
    gate)
      # The gate every growth path asks, for a caller that is not this
      # script — the floor's start and wake (#993). rc 1 and the refusal when
      # the pool is past its critical mark (or held there); rc 0 otherwise.
      shift
      { [ "$#" -ge 1 ] && [ "$#" -le 2 ]; } || usage_error "usage: crew disk gate <box> [<what is refused>]"
      # A deep sleeper is not started by a bare `box start` either (#993):
      # the floor's starts ask this gate first, and only `crew start` wakes it.
      sleep_start_refusal "$1" "${2:-it is not started}" || return 1
      disk_growth_gate "$1" "${2:-it is not started}"
      return ;;
    restore-superseded)
      shift
      { [ "$#" -eq 1 ] || { [ "$#" -eq 2 ] && [ "$2" = --yes ]; }; } || usage_error "usage: crew disk restore-superseded <box> [--yes]"
      need_box
      require_operator_config "crew disk restore-superseded"
      sleep_restore_superseded "$1" "${2:-}"
      return ;;
    --json) json=1; shift; [ "$#" -eq 0 ] || usage_error "usage: $(synopsis_of disk)" ;;
    "") : ;;
    -h|--help) show_help disk; return 0 ;;
    *) usage_error "unknown argument '$sub' (usage: $(synopsis_of disk))" ;;
  esac
  need_box
  local s
  s="$(disk_survey)"
  [ -n "$s" ] || die "the disk survey could not be written to $(disk_dir)"
  if [ "$json" -eq 1 ]; then printf '%s\n' "$s"; return 0; fi
  disk_report "$s"
  echo
  echo "what holds the gap (snapshots, untrimmed VM disks, cached images, orphans) is root's to itemize:"
  echo "  sudo bash $CREW_ROOT/shared/lib/host/pool-holders.sh [--pool $(jq -r '.pool.name' <<<"$s")] [--json] [--record $(disk_dir)]"
}

# tick_sleep BOX WHY IDLE_S — deep-sleep BOX (#993 B2): the host pass chose
# it (shared/lib/host/sleep.sh says who and why). Its disk goes back to its
# `armed` checkpoint while it is stopped — every block written since the cut
# back to the pool — so nothing may live only on that disk first:
#
#   - its memory must be in the store from a drain NOTHING RAN AFTER, and
#   - no tree on it may hold work no remote has.
#
# A stop crew made right after a drain that counted no such tree is that
# proof (sleep_drain_fresh), and the box sleeps straight away. Anything else —
# crew down --force, a host reboot, a crashed guest, a drain that counted
# dirty trees — and the box is STARTED to settle it first: its trees are
# preserved (shared/lib/host/sleep-preserve.sh, run in the guest: pushed as
# wip/ refs, recorded), it is drained, and stopped. That start is not asked
# of the disk guard: it grows nothing, and it is the way to the sleep that
# frees the disk. Any step that fails leaves the box as it was, stopped and
# not asleep, and says why.
#
# Under the box's sleep lock, shared with the starts that would race it (the
# tick's admission, crew start, and the floor's starts, which ask
# `crew disk gate` and are refused while a sleep holds it); the stop is read
# again under it before the restore.
#
# rc 0 asleep · 1 refused or failed (said; a failed boot-to-drain is stamped,
# and not tried again for DEEP_SLEEP_RETRY_AFTER) · 3 skipped this pass (the
# start to drain it does not fit the memory budget). Run by sleep_pass, never
# by hand.
tick_sleep() {
  local name="$1" why="${2:-idle}" idle="${3:-0}" intent
  case "$idle" in ''|*[!0-9]*) idle=0 ;; esac
  if sleep_is_asleep "$name"; then echo "  $name: deep asleep already"; return 0; fi
  intent="$(intent_of "$name")"
  [ "$intent" = on-duty ] || { echo "  $name: not deep-slept — $intent by the operator"; return 1; }
  if ! sleep_lock "$name" 0; then
    echo "  $name: not deep-slept — a start holds its lock right now"
    return 1
  fi
  tick_sleep_locked "$name" "$why" "$idle"
  local rc=$?
  sleep_unlock
  return "$rc"
}

tick_sleep_locked() {
  local name="$1" why="$2" idle="$3" st refusal ver hold_rc=0 out rc=0 pstate
  st="$(box_state "$name")"
  [ "$st" = stopped ] || { echo "  $name: not deep-slept — its box is $st; only a stopped member sleeps"; return 1; }
  if [ -n "$(store_py memory-held --box "$name" 2>/dev/null)" ]; then
    echo "  $name: not deep-slept — its memory is held for a reset's write-back already (crew reset $name)"
    return 1
  fi
  refusal="$(reset_checkpoint_refusal "$name")"
  if [ -n "$refusal" ]; then
    echo "  $name: not deep-slept — $refusal"
    return 1
  fi
  if ! sleep_drain_fresh "$name"; then
    # The start is weighed like the tick's admission: a host short of the
    # memory it takes is not asked for it, and the member waits for a pass
    # that has the room (rc 3: skipped, not failed).
    local short
    if ! short="$(sched_start_fits "$name" "$CONFIG_DIR")"; then
      echo "  $name: not deep-slept this pass — its last stop was not a clean drain, and the start to drain it does not fit ($short)"
      return 3
    fi
    echo "  $name: its last stop was not a clean drain — started to preserve its trees and drain it before it sleeps"
    if ! box start "$name" </dev/null >/dev/null 2>&1; then
      sleep_failed_note "$name" "the start to drain it failed"
      echo "  $name: not deep-slept — the start to drain it failed; it is as it was"
      return 1
    fi
    if ! wait_box_free_kb "$name" >/dev/null; then
      box down "$name" </dev/null >/dev/null 2>&1 || true
      sleep_failed_note "$name" "its guest did not answer to be drained"
      echo "  $name: not deep-slept — its guest did not answer to be drained; stopped again, as it was"
      return 1
    fi
    # Owing a re-stage (#1028 r8 K), its crontab is commented while it is up
    # for the drain; the gate at its next start makes it live again.
    ! restage_owed "$name" || bxn "$name" "$(host_pause_sh)" >/dev/null 2>&1 || true
    # One hold from the first tree read to the stop (#993 r3): the
    # preservation keeps the duty lock and hands it on, the drain reuses it,
    # and the stop ends it. No duty runs in between.
    out="$(bxn "$name" "export SLEEP_PRESERVE_HOLD_S=$((SLEEP_CLEAN_DRAIN_S + 60))
$(cat "$CREW_ROOT/shared/lib/host/sleep-preserve.sh")" 2>&1 | tr -d '\r')" || rc=$?
    if [ "$rc" -ne 0 ] || [ "$(tail -1 <<<"$out" | cut -d' ' -f1)" != preserved ]; then
      box down "$name" </dev/null >/dev/null 2>&1 || true
      local fails; fails="$(grep '^FAILED' <<<"$out" | head -3 | paste -sd';' - | cut -c1-400)"
      sleep_failed_note "$name" "its trees could not all be preserved: ${fails:-rc $rc}"
      echo "  $name: not deep-slept — its trees could not all be preserved (rc $rc): $fails; stopped again, as it was (not tried again for $(policy_value DEEP_SLEEP_RETRY_AFTER))"
      return 1
    fi
    grep -E '^(preserved|dropped) /' <<<"$out" | sed "s/^/  $name: /" || true
    # The drain takes the duty lock and keeps it to the stop: no duty runs
    # between what it counts and the restore.
    if ! ( CREW_DRAIN_HOLD=1 cmd_drain "$name" ) >/dev/null 2>&1; then
      drain_hold_release "$name"
      box down "$name" </dev/null >/dev/null 2>&1 || true
      sleep_failed_note "$name" "its drain to the store failed"
      echo "  $name: not deep-slept — its drain to the store failed; stopped again, as it was"
      return 1
    fi
    if ! sleep_drain_held "$name"; then
      # Not a failure of the member's: a duty got in. Tried again next pass.
      drain_hold_release "$name"
      echo "  $name: not deep-slept this pass — a duty took its lock between the preservation and the drain; left running, the host tick stops it when it is idle"
      return 3
    fi
    local left; left="$(sleep_drain_dirty "$name")"
    if [ "$left" != 0 ]; then
      # Under one hold nothing new can appear: what the drain still counts
      # is work the preservation did not put on a remote.
      drain_hold_release "$name"
      box down "$name" </dev/null >/dev/null 2>&1 || true
      sleep_failed_note "$name" "its drain still counted $left piece(s) of work no remote has after the preservation"
      echo "  $name: not deep-slept — its drain still counted $left piece(s) of work no remote has after the preservation; stopped again, as it was"
      return 1
    fi
    if ! box down "$name" </dev/null >/dev/null 2>&1; then
      drain_hold_release "$name"
      sleep_failed_note "$name" "drained, but the stop failed"
      echo "  $name: not deep-slept — drained, but the stop FAILED; the host tick stops it when it is idle"
      return 1
    fi
    sleep_note_stop "$name" 1
    st="$(box_state "$name")"
    [ "$st" = stopped ] || { echo "  $name: not deep-slept — its box is $st after the stop"; return 1; }
  fi
  # What it wakes with is the store's: a member the store holds nothing for
  # would wake to nothing.
  if [ -z "$(store_py states --box "$name" 2>/dev/null | head -1)" ]; then
    echo "  $name: not deep-slept — the store holds none of its memory (never drained); it would wake to nothing"
    return 1
  fi
  ver="$(checkpoint_field CHECKPOINT_VERSION "$name")"
  store_py memory-hold --box "$name" >/dev/null 2>&1 || hold_rc=$?
  if [ "$hold_rc" -ne 0 ]; then
    echo "  $name: not deep-slept — the store could not hold its memory (rc $hold_rc); nothing changed"
    return 1
  fi
  # The stop, read again under the lock, right before the disk goes back.
  st="$(box_state "$name")"
  if [ "$st" != stopped ]; then
    store_py memory-release --box "$name" >/dev/null 2>&1 || true
    echo "  $name: not deep-slept — its box is $st now (started meanwhile); its memory released"
    return 1
  fi
  # Its checkpoint's staging comes back with the disk, as on a reset (#1014):
  # one cut before the fleet's repository last changed owes a re-stage, which
  # its wake makes strictly (member_restage_gate), or it is not put on duty.
  restage_owed_after_restore "$name"
  # Not asked of the disk guard: a restore only shrinks a disk, so a sleep
  # runs past the critical mark too.
  if ! box restore "$name" "$RESET_LABEL" --force </dev/null >/dev/null 2>&1; then
    store_py memory-release --box "$name" >/dev/null 2>&1 || true
    restage_putback "$name"
    echo "  $name: deep sleep FAILED — the restore to $RESET_LABEL did not take; the box is stopped and as it was, its memory released"
    return 1
  fi
  rm -f "$(sleep_dir)/clean/$name" 2>/dev/null || true
  sleep_failed_clear "$name"
  if ! sleep_record "$name" "$why" "$idle"; then
    echo "  $name: deep-slept, but its record could not be written under $(sleep_dir) — it wakes like a reset box: crew reset $name writes its memory back"
    return 1
  fi
  echo "  $name: deep-slept ($why, idle $(sleep_human "$idle")) — its disk back to $RESET_LABEL (crew@$ver), its memory held in the store; it wakes on its next work"
}

# sleep_wake_finish BOX — a deep sleeper's box is up and answering: before
# its first duty, its pool credentials go back and its memory is written back
# from the store under its duty lock (the reset's own write-back), then it is
# awake. rc 0 awake (or never asleep) · 1 its memory did not come back, and it
# stays asleep for the next start to retry.
sleep_wake_finish() {
  local name="$1" line since
  sleep_is_asleep "$name" || return 0
  if sleep_diverged "$name"; then
    echo "  $name: still diverged from its memory — nothing written back; crew disk restore-superseded $name"
    return 1
  fi
  line="$(sleep_line "$name")"; since="${line%% *}"
  pool_fanout "$name" all "wake" || true
  local rc=0
  reset_restore_memory "$name" sleep || rc=$?
  if [ "$rc" -eq 2 ]; then
    sleep_wake_diverged "$name"
    return 1
  elif [ "$rc" -ne 0 ]; then
    echo "  $name: woke from deep sleep, but its memory did not come back from the store (above) — still asleep; the next start retries the write-back"
    return 1
  fi
  sleep_clear "$name"
  echo "  $name: awake from deep sleep (asleep since $(date -u -d "@$since" +%Y-%m-%dT%H:%MZ 2>/dev/null || echo '?')) — re-cloned from $RESET_LABEL, its memory written back before its first duty"
}

# sleep_wake_diverged BOX — the write-back found BOX had already run a duty
# from its checkpoint, without its memory (#993 r2): a start the write-back
# did not follow within the marker's grace. What it has is NOT newer than the
# store's in any sense that counts — it is the checkpoint plus a duty run
# blind, not derived from the memory it slept with — so the store's copy stays
# authoritative and held, and nothing is written over either:
#
#   - its trees are pushed as wip/ refs (sleep-preserve.sh), best effort;
#   - what it ran with (its ~/duty state, trees and logs aside) is set aside on
#     the host under <state>/sleep/superseded/;
#   - it is stopped, still asleep, and marked diverged: its wakes are held, and
#     the sentinel shows a sleep-diverged finding, until the operator runs
#     `crew disk restore-superseded BOX`.
sleep_wake_diverged() {
  local name="$1" keep pres prc=0
  keep="$(sleep_dir)/superseded/$name-$(date -u +%Y%m%dT%H%M%SZ)"
  mkdir -p "$keep" 2>/dev/null || true
  pres="$(bxn "$name" "$(cat "$CREW_ROOT/shared/lib/host/sleep-preserve.sh")" 2>&1 | tr -d '\r')" || prc=$?
  printf '%s\n' "$pres" >"$keep/preserve.out" 2>/dev/null || true
  # shellcheck disable=SC2016  # expands inside the box
  bxn "$name" 'tar -C "$HOME/duty" -cf - --exclude=./trees --exclude=./work --exclude=./logs --exclude=./lib . 2>/dev/null' \
    >"$keep/box-duty.tar" 2>/dev/null </dev/null || true
  # The set-aside copy must be one (#993 r3): non-empty and a tar that lists.
  # Without it the recovery refuses — the stop itself loses nothing, the disk
  # keeps what it ran with.
  local tar_ok=1
  { [ -s "$keep/box-duty.tar" ] && tar -tf "$keep/box-duty.tar" >/dev/null 2>&1; } || tar_ok=0
  box down "$name" </dev/null >/dev/null 2>&1 || true
  sleep_diverged_note "$name" "$keep"
  echo "  $name: NOT awake — its own duty ran from its checkpoint before its memory came back (its .memory-pending was gone), so what it has is not derived from the store's. The store's memory stays authoritative and held; the box is stopped again, still asleep, and its wakes are held."
  if [ "$prc" -eq 0 ] && [ "$(tail -1 <<<"$pres" | cut -d' ' -f1)" = preserved ]; then
    echo "  $name: its trees are on its remote as wip/ refs ($(tail -1 <<<"$pres"))"
  else
    echo "  $name: its trees could NOT all be pushed (see $keep/preserve.out) — its disk still holds them"
  fi
  if [ "$tar_ok" -eq 1 ]; then
    echo "  $name: what it ran with (its ~/duty) is set aside at $keep/box-duty.tar"
  else
    echo "  $name: what it ran with could NOT be set aside ($keep/box-duty.tar is empty or not a tar) — its disk still holds it"
  fi
  echo "  $name: recover with: crew disk restore-superseded $name --yes (its disk back to $RESET_LABEL, the store's memory written back, awake)"
}

# sleep_restore_superseded BOX — the operator's way out of a diverged wake:
# BOX's disk goes back to its checkpoint (which carries .memory-pending), and
# it is started the way `crew start` wakes a sleeper, so the store's memory is
# written back before its first duty. Refused while its trees could not be
# pushed: that disk still holds work no remote has.
sleep_restore_superseded() {
  local name="$1" yes="${2:-}" at keep st last
  box_exists "$name" || die "no box named '$name' — 'crew status' lists the roster"
  [ "$(intent_of "$name")" != off-duty ] || die "$name is off duty — 'crew hire $name' puts it back on duty"
  tick_conf_knobs
  sleep_diverged "$name" || { echo "  $name: nothing to restore — its last wake did not diverge"; return 0; }
  # shellcheck disable=SC2034  # at only holds its field's place
  read -r at keep <"$(sleep_dir)/diverged/$name"
  # Fail CLOSED (#993 r3): the restore wipes the disk, so it goes ahead only
  # on proof that nothing on it is lost — every tree pushed, and what it ran
  # with set aside as a tar that lists.
  last="$(tail -1 "$keep/preserve.out" 2>/dev/null || true)"
  if [ ! -s "$keep/preserve.out" ] || grep -q '^FAILED' "$keep/preserve.out" 2>/dev/null \
     || ! [[ "$last" =~ ^preserved\ [0-9]+$ ]]; then
    echo "  $name: REFUSED — there is no proof its trees were all pushed ($keep/preserve.out is missing or names a failure); its disk may hold work no remote has. Push or discard it by hand (box exec $name), then write the line 'preserved 0' to $keep/preserve.out and run this again"
    return 1
  fi
  if [ ! -s "$keep/box-duty.tar" ] || ! tar -tf "$keep/box-duty.tar" >/dev/null 2>&1; then
    echo "  $name: REFUSED — what it ran with was not set aside ($keep/box-duty.tar is missing, empty or not a tar). Copy its ~/duty off by hand (box start $name; box exec $name -- tar -C ~/duty -cf - . >$keep/box-duty.tar; box down $name), then run this again"
    return 1
  fi
  if [ "$yes" != --yes ]; then
    if [ -t 0 ] && [ -t 1 ]; then
      local answer=""
      printf '  %s: its disk goes back to %s and the store'"'"'s memory is written back; what it ran with stays at %s. Go ahead? [y/N] ' "$name" "$RESET_LABEL" "$keep"
      read -r answer || answer=""
      case "$answer" in y|Y|yes) ;; *) echo "  $name: nothing changed"; return 1 ;; esac
    else
      echo "  $name: REFUSED — this puts its disk back to $RESET_LABEL; confirm with: crew disk restore-superseded $name --yes"
      return 1
    fi
  fi
  st="$(box_state "$name")"
  [ "$st" = stopped ] || { echo "  $name: REFUSED — its box is $st; crew stop $name first"; return 1; }
  sleep_lock "$name" 120 || { echo "  $name: REFUSED — a deep sleep or a start of it holds its lock; try again in a minute"; return 1; }
  # Its checkpoint's staging comes back with the disk, as on a reset (#1014):
  # owed when cut before the fleet's repository last changed, the bring-up
  # below re-stages it strictly, or it is not put on duty.
  restage_owed_after_restore "$name"
  if ! box restore "$name" "$RESET_LABEL" --force </dev/null >/dev/null 2>&1; then
    sleep_unlock
    restage_putback "$name"
    echo "  $name: the restore to $RESET_LABEL did not take — nothing changed; still diverged"
    return 1
  fi
  sleep_unlock
  sleep_diverged_clear "$name"
  echo "  $name: its disk is back to $RESET_LABEL; waking it with the store's memory"
  # As `crew start` wakes it: on duty again, or held if it does not come up.
  intent_clear "$name"
  member_bring_up "$name" || { restage_owed_failed "$name" || intent_set "$name" stopped; echo "  $name: held again — it did not come up"; return 1; }
  echo "  $name: on duty — the host tick wakes it when its board has work"
}

# tick_evict BOX — stop an idle BOX to make room for a better-ranked candidate
# (#936). Never one in a session (3). Its board digests are dropped so the
# next tick weighs what it was woken for again.
tick_evict() {
  local name="$1" pstate
  read -r pstate _ <<<"$(drain_probe "$name")"
  if [ "$pstate" != idle ]; then
    echo "  $name: not stopped for room — a duty holds its lock ($pstate)"
    return 3
  fi
  echo "  $name: stopping to make room (drained to the store first)"
  ( CREW_DRAIN_HOLD=1 cmd_drain "$name" ) >/dev/null 2>&1 || { echo "  $name: drain failed — not stopped for room"; return 1; }
  box down "$name" </dev/null || { drain_hold_release "$name"; echo "  $name: stop FAILED"; return 1; }
  sleep_note_stop "$name" 1
  rm -f -- "$(TICK_DIGEST_DIR)/$name".*.digest
  return 0
}

# The last command is the status source returns, under set -e (#1058).
:
