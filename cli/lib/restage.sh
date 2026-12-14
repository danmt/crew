# cli/lib/restage.sh — re-staging a member's fleet definition: what is owed,
# the backoff, the epoch and the lock.
# Sourced by cli/crew; no module runs on its own (#1058).
# shellcheck shell=bash


# tick_restage MEMBER — the member's fleet definition, staged again on a wake
# (#886): the registry, its own narrowing, fleet.conf (the panel) and the
# roster, then converged in the box by bin/registry-sync.sh under install.sh's
# veto. A registry the operator changed after hire reaches the box at its next
# wake, not only at its next upgrade. A failure is said and changes nothing:
# the box keeps what it was last staged with.
#
# tick_restage MEMBER strict — the same, for a member that must not go on
# duty with what it was staged with before (a fleet's repository changed,
# #1014). rc 1: a failure that may pass (the staging, or the sync, failed) ·
# rc 2: one that will not — a registry the box's veto LEFT UNCHANGED (the file
# is named), or a box with no registry-sync.sh. The reason is said.
tick_restage() {
  local name="$1" strict="${2:-}" out rc=0 label feed_err
  if ! stage_fleet_definition "$name" >/dev/null 2>&1; then
    echo "  $name: its fleet definition could not be re-staged on this wake — it keeps what it was last staged with"
    return 1
  fi
  out="$(bxn "$name" 'bash ~/duty/bin/registry-sync.sh' 2>&1)" || rc=$?
  if [ "$rc" -ne 0 ]; then
    if [ -n "$strict" ] && [ "$rc" -eq 127 ]; then
      echo "  $name: its box has no ~/duty/bin/registry-sync.sh (an engine older than #886), so it cannot take the fleet's repository — crew upgrade $name installs one"
      return 2
    fi
    echo "  $name: its fleet definition could not be re-staged on this wake — it keeps what it was last staged with"
    return 1
  fi
  case "$out" in
    *"LEFT UNCHANGED"*)
      if [ -n "$strict" ]; then
        # registry-apply.sh names the file it left: repos.txt or notify-repos.txt.
        label="$(sed -n 's/^crew: [^:]*: \([A-Za-z.-]*\) diverged from its last transported value.*/\1/p' <<<"$out" | head -1)"
        echo "  $name: its box's ~/duty/${label:-repos.txt} was changed in the box, so the fleet's repository was LEFT UNCHANGED there — fix that file, or reset its box (crew reset $name), then crew start $name, which re-stages"
        return 2
      fi
      echo "  $name: re-staged — $(grep -m1 'LEFT UNCHANGED' <<<"$out" | tr -d '\r')" ;;
  esac
  # A fleet that reads through the host (#1024): the member's replica is
  # brought to the host's copy before the wake's tick reads it. Said only
  # when it fails; the checkout waits for a feed rather than read GitHub.
  if mirror_enabled; then
    feed_err="$(mktemp)"
    mirror_feed_member "$name" >/dev/null 2>"$feed_err" || sed "s/^/  $name: /" "$feed_err"
    rm -f -- "$feed_err"
  fi
  return 0
}

# A member whose fleet's repository changed (#1014: every member of a
# migrated fleet, each the host's hold lets go, and one whose disk went back
# to a checkpoint cut before the change) owes a re-stage:
# store/restage-owed/<member> reads "owed" — its reason and the count of
# failures in a row on lines 2 and 3 once one may-pass failure happened — or
# "failed" and the reason once a re-stage of it failed for good. Nothing puts
# it on duty before member_restage_gate has re-staged it, strictly.
restage_owed_file() { printf '%s/store/restage-owed/%s' "$CONFIG_DIR" "$1"; }
# restage_owed MEMBER — owes a re-stage: its marker, or, on a fleet that has
# migrated (a readable epoch above 0), a record of the epoch it took that is
# missing (a member moved in from a fleet that never migrated, #1028 r9 3a),
# names another fleet (one moved here by a roster edit, r8 J) or is older
# than the fleet's. That one is marked here, so the floor, which reads only
# the marker, sees it too: the tick's lift asks this of every member, every
# tick (#1028 r9 3b). A fleet that never migrated owes nothing but a marker.
restage_owed() {
  [ ! -f "$(restage_owed_file "$1")" ] || return 0
  local rec fe
  fe="$(fleet_repo_epoch)"
  case "$fe" in ''|corrupt|0|*[!0-9]*) return 1 ;; esac
  rec="$(restage_epoch_of "$1")"
  fleet_id_warm
  if [ -n "$rec" ] && [ "${rec%:*}" = "$FLEET_ID_CACHED" ]; then
    case "${rec##*:}" in ''|*[!0-9]*) ;; *) [ "${rec##*:}" -lt "$fe" ] || return 1 ;; esac
  fi
  restage_owed_set "$1" owed
}
# Its lines: owed|failed · the last failure's reason · may-pass failures in a
# row · when the last one was (epoch seconds).
restage_owed_set() { # MEMBER owed|failed [REASON [FAILS [AT]]]
  mkdir -p "$CONFIG_DIR/store/restage-owed" && {
    printf '%s\n' "$2"
    [ -z "${3:-}${4:-}${5:-}" ] || printf '%s\n' "${3:-}"
    [ -z "${4:-}${5:-}" ] || printf '%s\n' "${4:-0}"
    [ -z "${5:-}" ] || printf '%s\n' "$5"
  } >"$(restage_owed_file "$1")"
}
restage_owed_state() { head -1 "$(restage_owed_file "$1")" 2>/dev/null; }
restage_owed_failed() { [ "$(restage_owed_state "$1")" = failed ]; }
restage_owed_reason() { sed -n '2p' "$(restage_owed_file "$1")" 2>/dev/null; }
restage_owed_num() { # MEMBER LINE — a count on that line, or 0
  local n; n="$(sed -n "${2}p" "$(restage_owed_file "$1")" 2>/dev/null)"
  case "$n" in ''|*[!0-9]*) echo 0 ;; *) echo "$n" ;; esac
}
restage_owed_fails() { restage_owed_num "$1" 3; }
# restage_owed_tried MEMBER — a re-stage it owes has failed: held (failed),
# or owed with may-pass failures counted.
restage_owed_tried() { restage_owed_failed "$1" || { [ "$(restage_owed_state "$1")" = owed ] && [ "$(restage_owed_fails "$1")" -gt 0 ]; }; }
restage_owed_clear() { rm -f "$(restage_owed_file "$1")" "$CONFIG_DIR/store/restage-alerted/$1" "$CONFIG_DIR/store/restage-unreadable/$1"; }
# restage_unreadable_note MEMBER PSTATE — an owed member up whose duty lock
# cannot be read is never re-staged in place (a run may be going): counted
# by tick, and from RESTAGE_UNREADABLE_AFTER on in a row said to the
# operator once, as a drain that timed out is (#1028 r10 F3b); crew status
# says it while it lasts.
RESTAGE_UNREADABLE_AFTER=${CREW_RESTAGE_UNREADABLE_AFTER:-3}
restage_unreadable_note() { # MEMBER PSTATE
  local f n
  f="$CONFIG_DIR/store/restage-unreadable/$1"
  if [ "$2" != unreadable ]; then rm -f "$f"; return 0; fi
  n="$(head -1 "$f" 2>/dev/null)"; case "$n" in ''|*[!0-9]*) n=0 ;; esac
  n=$((n + 1))
  mkdir -p "${f%/*}" && printf '%s\n' "$n" >"$f"
  [ "$n" -eq "$RESTAGE_UNREADABLE_AFTER" ] || return 0
  local id; id="$(this_fleet_id)"
  echo "ALERT: fleet $id: $1 owes a re-stage, and its duty lock could not be read for $n ticks — it is not re-staged under a run that may be going" >&2
  sentinel_alert "$id" "⚠️ $(hostname): fleet $id: $1 owes a re-stage with its fleet's repository, and its duty lock could not be read for $n ticks in a row — it is not re-staged under a run that may be going; crew --fleet $id stop $1 drains it, and its next start re-stages it"
}
restage_unreadable_ticks() {
  local n; n="$(head -1 "$CONFIG_DIR/store/restage-unreadable/$1" 2>/dev/null)"
  case "$n" in ''|*[!0-9]*) echo 0 ;; *) echo "$n" ;; esac
}
# May-pass failures in a row before the alert that says so; repeated at most
# once a day while it lasts (#1028 r8 C).
RESTAGE_ALERT_AFTER="${CREW_RESTAGE_ALERT_AFTER:-3}"
RESTAGE_ALERT_EVERY_S="${CREW_RESTAGE_ALERT_EVERY_S:-86400}"
# The tick's period, and the cap of the admit's back-off after may-pass
# failures: 1 tick, then 2, 4 … up to an hour (#1028 r8 C).
RESTAGE_TICK_S="${CREW_RESTAGE_TICK_S:-300}"
RESTAGE_BACKOFF_MAX_S="${CREW_RESTAGE_BACKOFF_MAX_S:-3600}"
# restage_backoff MEMBER — rc 0 (and the time it waits until, said) while an
# owed member's may-pass failures keep its admit back.
restage_backoff() {
  local n at wait now
  [ "$(restage_owed_state "$1")" = owed ] || return 1
  n="$(restage_owed_fails "$1")"; at="$(restage_owed_num "$1" 4)"
  [ "$n" -gt 0 ] && [ "$at" -gt 0 ] || return 1
  wait=$RESTAGE_TICK_S; while [ "$n" -gt 1 ] && [ "$wait" -lt "$RESTAGE_BACKOFF_MAX_S" ]; do wait=$((wait * 2)); n=$((n - 1)); done
  [ "$wait" -le "$RESTAGE_BACKOFF_MAX_S" ] || wait=$RESTAGE_BACKOFF_MAX_S
  now="$(date +%s)"
  # Half a tick of slack: the tick that falls on the boundary waits too.
  [ "$now" -lt $((at + wait + RESTAGE_TICK_S / 2)) ] || return 1
  date -u -d "@$((at + wait + RESTAGE_TICK_S / 2))" +%H:%MZ 2>/dev/null || echo later
}
# THE FLEET'S REPOSITORY EPOCH (#1014). A count the migration raises when it
# moves something (FLEET_REPO written, repos.txt or a scope set aside), in
# store/fleet-repo-epoch, written whole and moved into place. A fleet that
# never migrated has none, and so owes nothing on a restore. A member's
# strict re-stage records "<fleet>:<epoch>" host-wide, so a record follows a
# member moved to another fleet (restage_owed); a cut copies it into the
# checkpoint (CHECKPOINT_REPO_EPOCH): a disk put back to a checkpoint of
# another fleet, or older than the fleet's epoch, owes a re-stage. A file
# that is there but cannot be read as a count reads "corrupt", and a restore
# then owes (r8 G); no file is a fleet that never migrated, whatever a record
# says (r9 2). The next migrate-repo rewrites a corrupt one above every
# epoch a record or a checkpoint of the fleet names (fleet_repo_epoch_bump).
fleet_repo_epoch_file() { printf '%s/store/fleet-repo-epoch' "$CONFIG_DIR"; }
restage_epoch_file() { printf '%s/restage-epoch/%s' "$HOST_STATE_DIR" "$1"; }
# fleet_id_warm — FLEET_ID_CACHED set for this CONFIG_DIR. Called where it
# is not inside $(…), so the cache outlives the call (#1028 r9 6).
fleet_id_warm() {
  [ "${FLEET_ID_CACHED_FOR:-}" = "$CONFIG_DIR" ] || { FLEET_ID_CACHED="$(this_fleet_id)"; FLEET_ID_CACHED_FOR="$CONFIG_DIR"; }
}
fleet_id_cached() {
  fleet_id_warm
  printf '%s\n' "$FLEET_ID_CACHED"
}
# fleet_repo_epoch_traces — the epochs this fleet's records and checkpoints
# name, one a line.
fleet_repo_epoch_traces() {
  local id f v
  id="$(fleet_id_cached)"
  for f in "$HOST_STATE_DIR"/restage-epoch/* "$(checkpoint_dir)"/*.conf; do
    [ -f "$f" ] || continue
    case "$f" in *.conf) v="$(sed -n 's/^CHECKPOINT_REPO_EPOCH=//p' "$f" 2>/dev/null | tail -1)" ;; *) v="$(head -1 "$f" 2>/dev/null)" ;; esac
    [ "${v%:*}" = "$id" ] || continue
    case "${v##*:}" in ''|*[!0-9]*) ;; *) printf '%s\n' "${v##*:}" ;; esac
  done
}
fleet_repo_epoch() {
  local f v
  f="$(fleet_repo_epoch_file)"
  if [ -e "$f" ]; then
    v="$(head -1 "$f" 2>/dev/null)"
    case "$v" in ''|*[!0-9]*) echo corrupt ;; *) echo "$v" ;; esac
  fi
  # No file: never migrated, whatever any record says (#1028 r9 2).
  return 0
}
# fleet_repo_epoch_bump — above every epoch the fleet ever had, whatever the
# file says now: monotonic across a lost or corrupt file.
fleet_repo_epoch_bump() {
  local e max=0 f
  e="$(fleet_repo_epoch)"
  case "$e" in ''|corrupt) ;; *) max="$e" ;; esac
  while read -r e; do [ -z "$e" ] || [ "$e" -le "$max" ] || max="$e"; done < <(fleet_repo_epoch_traces)
  f="$(fleet_repo_epoch_file)"
  if ! { mkdir -p "$CONFIG_DIR/store" && printf '%s\n' "$((max + 1))" >"$f.tmp.$$" && mv -f "$f.tmp.$$" "$f"; }; then
    rm -f "$f.tmp.$$"; return 1
  fi
}
restage_epoch_of() { head -1 "$(restage_epoch_file "$1")" 2>/dev/null || true; }
restage_epoch_set() { # MEMBER RECORD (empty: none)
  if [ -z "$2" ]; then rm -f "$(restage_epoch_file "$1")"; return 0; fi
  mkdir -p "$HOST_STATE_DIR/restage-epoch" && printf '%s\n' "$2" >"$(restage_epoch_file "$1")"
}
# restage_done MEMBER — a strict re-stage made: the debt cleared, the epoch
# it took recorded, as this fleet's.
restage_done() {
  restage_owed_clear "$1"
  local e; e="$(fleet_repo_epoch)"
  case "$e" in ''|corrupt) ;; *) restage_epoch_set "$1" "$(fleet_id_cached):$e" ;; esac
}
# restage_save MEMBER / restage_putback MEMBER — the marker and the record as
# they were, put back when the restore they were changed for did not happen
# (#1028 r8 H).
restage_save() {
  RS_SAVED_MARK=""; RS_SAVED_HAD=0
  if [ -f "$(restage_owed_file "$1")" ]; then RS_SAVED_HAD=1; RS_SAVED_MARK="$(cat "$(restage_owed_file "$1")"; printf x)"; fi
  RS_SAVED_REC="$(restage_epoch_of "$1")"
}
restage_putback() {
  if [ "$RS_SAVED_HAD" -eq 1 ]; then printf '%s' "${RS_SAVED_MARK%x}" >"$(restage_owed_file "$1")"
  else rm -f "$(restage_owed_file "$1")"; fi
  restage_epoch_set "$1" "$RS_SAVED_REC"
}
# restage_owed_after_restore MEMBER — its disk is going back to its
# checkpoint: owed when that checkpoint is another fleet's, older than the
# fleet's epoch, or the epoch cannot be read; its record follows the disk.
# Nothing on a fleet that never migrated. restage_save first, so a restore
# that fails puts both back.
restage_owed_after_restore() {
  local fe ce n
  restage_save "$1"
  fe="$(fleet_repo_epoch)"
  [ -n "$fe" ] || return 0
  ce="$(checkpoint_field CHECKPOINT_REPO_EPOCH "$1")"
  restage_epoch_set "$1" "$ce"
  n=""
  if [ "${ce%:*}" = "$(fleet_id_cached)" ]; then
    case "${ce##*:}" in ''|*[!0-9]*) ;; *) n="${ce##*:}" ;; esac
  fi
  if [ "$fe" != corrupt ] && [ -n "$n" ] && [ "$n" -ge "$fe" ]; then return 0; fi
  [ -f "$(restage_owed_file "$1")" ] || restage_owed_set "$1" owed
}

# restage_alert MEMBER ID TEXT — the may-pass alert, at most once a day.
restage_alert() {
  local f last now
  f="$CONFIG_DIR/store/restage-alerted/$1"; now="$(date +%s)"
  last="$(head -1 "$f" 2>/dev/null)"; case "$last" in ''|*[!0-9]*) last=0 ;; esac
  [ $((now - last)) -ge "$RESTAGE_ALERT_EVERY_S" ] || return 0
  mkdir -p "${f%/*}" && printf '%s\n' "$now" >"$f"
  mkdir -p "$(dirname "$(fleet_repo_hold_stamp)")" && printf '%s\trestage %s\n' "$2" "$1" >"$(fleet_repo_hold_stamp)"
  echo "ALERT: fleet $2: $1 could not be re-staged with its fleet's repository $(restage_owed_fails "$1") times in a row" >&2
  sentinel_alert "$2" "⚠️ $(hostname): fleet $2: $3"
}

# restage_lock_take MEMBER — its box's duty lock taken, and held by a holder
# of its own, for an in-place re-stage (#1028 r10 F3a): a cron tick.sh that
# had started before its crontab was commented — still in its vitals, not
# yet at the lock — cannot begin a duty on a half-made staging. rc 0 when
# held; released by restage_lock_drop (the stop hold's own release,
# sleep_hold_release_sh), and by the box going down.
RESTAGE_LOCK_HELD=""
restage_lock_take() {
  local out
  # shellcheck disable=SC2016  # expands inside the box
  out="$(bxn "$1" '# crew-restage-lock
DUTY_DIR="${DUTY_DIR:-$HOME/duty}"; hold="${TMPDIR:-/tmp}/.crew-stop-hold"
command -v flock >/dev/null 2>&1 && command -v setsid >/dev/null 2>&1 || { echo "held 0"; exit 0; }
flock -n "$DUTY_DIR/.duty.lock" true 2>/dev/null || { echo "held 0"; exit 0; }
rm -f "$hold"
setsid flock -n "$DUTY_DIR/.duty.lock" sh -c '"'"'echo $$ >"$1"; exec sleep "$2"'"'"' _ "$hold" 600 </dev/null >/dev/null 2>&1 &
for _ in 1 2 3 4 5 6 7 8 9 10; do
  [ -s "$hold" ] && { echo "held 1"; exit 0; }
  kill -0 "$!" 2>/dev/null || break
  sleep 0.2
done
# Not taken in time: its spawn, and a holder it may have started late, are
# ended — no hold outlives this answer (#1028 r11).
kill "$!" 2>/dev/null
sleep 0.2
p="$(cat "$hold" 2>/dev/null)"
case "$p" in ""|*[!0-9]*) ;; *) kill "$p" 2>/dev/null ;; esac
rm -f "$hold"
echo "held 0"' </dev/null 2>/dev/null | tr -d '\r' | tail -1)"
  [ "$out" = "held 1" ] || return 1
  RESTAGE_LOCK_HELD="$1"
  # Dropped on every way out (#1028 r11): an exit, die, or a signal between
  # here and restage_lock_drop lets it go too.
  trap 'restage_lock_drop' EXIT
  trap 'restage_lock_drop; exit 130' INT
  trap 'restage_lock_drop; exit 143' TERM
}
restage_lock_drop() {
  [ -n "$RESTAGE_LOCK_HELD" ] || return 0
  local b="$RESTAGE_LOCK_HELD"
  RESTAGE_LOCK_HELD=""
  trap - EXIT INT TERM
  drain_hold_release "$b"
}

# restage_busy_said PSTATE — why a held box was not taken down at once.
restage_busy_said() {
  case "$1" in
    busy) echo "a duty is running: it finishes" ;;
    unreadable) echo "its duty lock could not be read, so it is not stopped under a run that may be going" ;;
    *) echo "its stop did not take" ;;
  esac
}

# restage_hold MEMBER REASON RC — a member its strict re-stage failed for.
# Its crontab commented and its box taken down: at once when idle, and when a
# duty may be running, drained first as crew stop would — a busy one is left
# to finish, crontab commented (#1028 F6).
#   RC 1 (may pass): not started this time and still owed, the failures
#   counted and timed; its next start tries again (the tick's after a
#   back-off), and from the RESTAGE_ALERT_AFTER-th in a row it alerts, once a
#   day at most.
#   RC 2: held — "failed", the reason recorded, the alert raised. The
#   operator's own intent (off duty, paused, stopped) is kept; only one on
#   duty is stopped, by the host, and the tick stops a busy one once idle.
restage_hold() { # MEMBER REASON RC
  local name="$1" reason="$2" rc="${3:-2}" id intent pstate="" down=1 fails advice
  # The lift's own hold on the duty lock (restage_lock_take) is let go
  # first: the probe below would read it as a run.
  [ "$RESTAGE_LOCK_HELD" != "$name" ] || restage_lock_drop
  id="$(this_fleet_id)"; intent="$(intent_of "$name")"
  bxn "$name" "$(host_pause_sh)" >/dev/null 2>&1 || true
  if [ "$(box_state "$name")" != stopped ]; then
    read -r pstate _ <<<"$(drain_probe "$name")"
    if [ "$pstate" = idle ]; then member_stop_now "$name" >/dev/null || down=0
    else down=0; fi
  fi
  if [ "$rc" -ne 2 ]; then
    fails=$(( $(restage_owed_fails "$name") + 1 ))
    restage_owed_set "$name" owed "$reason" "$fails" "$(date +%s)"
    echo "  $name: not started this time — it could not be re-staged with its fleet's repository ($reason); it still owes the re-stage, and its next start tries again"
    [ "$down" -eq 1 ] || echo "  $name: $(restage_busy_said "$pstate"): its crontab commented; its next wake tries the re-stage again"
    [ "$fails" -lt "$RESTAGE_ALERT_AFTER" ] ||
      restage_alert "$name" "$id" "$name could not be re-staged with its fleet's repository $fails times in a row ($reason); it is not started until it is"
    return 0
  fi
  [ "$down" -eq 1 ] || echo "  $name: $(restage_busy_said "$pstate"): its crontab commented, and the host tick stops it once idle"
  case "$intent" in
    off-duty|paused|stopped) : ;;
    *) if [ "$down" -eq 1 ]; then CREW_ACTOR="$FLEET_REPO_HOLD_ACTOR" intent_set "$name" stopped
       else CREW_ACTOR="$FLEET_REPO_HOLD_ACTOR" intent_set "$name" stopped stopping; fi ;;
  esac
  restage_owed_set "$name" failed "$reason"
  case "$intent" in
    off-duty) advice="crew hire $name puts it back on duty as it is" ;;
    paused) advice="fix that, then crew start $name — or crew start $name starts it as it is" ;;
    *) advice="crew start $name starts it as it is" ;;
  esac
  mkdir -p "$(dirname "$(fleet_repo_hold_stamp)")" && printf '%s\trestage %s\n' "$id" "$name" >"$(fleet_repo_hold_stamp)"
  echo "  $name: held — it could not be re-staged with its fleet's repository, so it does not go on duty ($reason); $advice"
  echo "ALERT: fleet $id: $name is held — it could not be re-staged with its fleet's repository" >&2
  sentinel_alert "$id" "⚠️ $(hostname): fleet $id: $name is held — it could not be re-staged with its fleet's repository: $reason; crew --fleet $id ${advice#crew }"
}

# member_restage_gate MEMBER [operator] — THE gate before anything puts
# MEMBER on duty, resumes its crontab or leaves its box up with one live
# (#1014): rc 0 at once when no re-stage is owed. Owed, its box (up, and
# answering) has its crontab commented and is re-staged strictly; done, the
# debt is cleared and, on duty, its crontab is live again. Failed: rc 1
# (restage_hold) — unless the operator's own start asked, which goes ahead,
# said, the debt dropped with the warning (and a record of another fleet's
# made this one's, so the drop holds).
member_restage_gate() { # MEMBER [operator]
  local name="$1" op="${2:-}" out rc=0 reason rec
  restage_owed "$name" || return 0
  bxn "$name" "$(host_pause_sh)" >/dev/null 2>&1 || true
  out="$(tick_restage "$name" strict)" || rc=$?
  if [ "$rc" -eq 0 ]; then
    [ -z "$out" ] || printf '%s\n' "$out"
    restage_done "$name"
    echo "  $name: re-staged with its fleet's repository — the re-stage it owed is done"
    [ "$(intent_of "$name")" != on-duty ] || task_cron_arm "$name" || true
    return 0
  fi
  reason="$(printf '%s\n' "$out" | tail -1 | sed "s/^  $name: //")"
  if [ -n "$op" ]; then
    printf '%s\n' "$out"
    echo "  $name: started as it is, by the operator — it was not re-staged with its fleet's repository ($reason); the re-stage it owed is dropped"
    restage_owed_clear "$name"
    # Taken as it is, as of the fleet's epoch now — or restage_owed would
    # read it owed again at once (no record, another fleet's, older).
    rec="$(fleet_repo_epoch)"
    case "$rec" in ''|corrupt) ;; *) restage_epoch_set "$name" "$(fleet_id_cached):$rec" ;; esac
    [ "$(intent_of "$name")" != on-duty ] || task_cron_arm "$name" || true
    return 0
  fi
  restage_hold "$name" "$reason" "$rc"
  return 1
}

# tick_restage_for_duty MEMBER — the tick's re-stage before it sets MEMBER
# to work: the gate when a re-stage is owed, the ordinary one otherwise.
tick_restage_for_duty() {
  if restage_owed "$1"; then member_restage_gate "$1"; return; fi
  tick_restage "$1" || true
}

# The last command is the status source returns, under set -e (#1058).
:
