# shellcheck shell=bash
# shared/lib/host/sleep.sh — deep sleep (#993 B2, D8): cold storage for a
# member that has had no work for days.
#
# Disk scales with the fleets that are WORKING, not with every fleet on the
# host. A stopped box gives back its memory and its CPU, but not its disk:
# everything it wrote since its `armed` checkpoint stays on the pool. Deep
# sleep is the step that gives that back, and loses nothing on the way:
#
#   SLEEP  Nothing may live only on the box's disk first. A stop crew made
#          right after a drain that counted no dirty tree, with no start since,
#          is the proof the store has it all (sleep_drain_fresh). Anything
#          else and tick_sleep starts the box, pushes every tree holding work
#          to a wip/ ref (sleep-preserve.sh, in the guest), drains it and
#          stops it — or does not sleep it. Then the store HOLDS its memory
#          (memory-hold, the hold a reset takes), and the box's disk goes back
#          to its own `armed` checkpoint while it is stopped. On btrfs that is the instance re-cloned from the
#          snapshot, copy-on-write: every block written since the cut goes
#          back to the pool. The box itself is KEPT. Removing the instance
#          would free nothing more (the checkpoint it would be re-cloned from
#          must stay, and it holds the same blocks) and would destroy the
#          snapshots D14 keeps: `bootstrapped`, `pristine` and the golds a
#          member carries. A record under $HOST_STATE_DIR/sleep/asleep says
#          it sleeps, since when and why.
#
#   WAKE   Nothing special decides a wake: the tick reads the board for a
#          sleeper as for any stopped member, and the host pass admits it, at
#          most DEEP_SLEEP_WAKES_PER_PASS a pass so a fleet waking at once is
#          spread out. Once its guest answers, and before its first duty, its
#          pool credentials go back and its memory is written back from the
#          store under its duty lock — the reset's own write-back. The
#          checkpoint carries `.memory-pending`, so the box's own cron holds
#          its ticks until then. Any start does it: the tick's, `crew start`,
#          and a sleeper found running by some other route is finished by the
#          next tick.
#
# WHO. A member on duty, stopped, in a fleet that is not a chair, with a
# valid `armed` checkpoint (the reset's own checks), whose store holds its
# memory and holds no write-back owed already, idle past its threshold:
# DEEP_SLEEP_AFTER (D8: 7 days), or its roster line's sleep=<n>d|<n>h|never.
# Past the warn mark the longest idle sleep first, ahead of their own
# threshold, down to DEEP_SLEEP_WARN_AFTER; at most DEEP_SLEEP_PER_PASS a pass.
#
# IDLE SINCE. The latest of: the end of its newest session in the store, its
# last wake, and the first pass that saw it (so a member with no session
# recorded counts from when the host first looked, never from the epoch).
#
# AT CRITICAL. A sleep only shrinks a disk, so it runs at every level, a
# blind pool included; a wake grows one, so the host pass holds it there with
# every other candidate (disk_admission_hold), and `crew start` with the
# growth gate.
#
# What it cannot carry: credentials set on the box since its checkpoint was
# cut by anything but the pool. They live on the box's disk and nowhere on the
# host (#765), and a stopped box cannot be read; the pool's entries go back at
# the wake. `crew reset --cut` after a credential change keeps a checkpoint
# current.
#
# Sourced by cli/crew; nothing here runs inside a box.

sleep_dir() { printf '%s/sleep\n' "$HOST_STATE_DIR"; }
sleep_file() { printf '%s/asleep/%s\n' "$(sleep_dir)" "$1"; }

# sleep_is_asleep BOX — 0 when BOX is deep asleep.
sleep_is_asleep() { [ -s "$(sleep_file "$1")" ]; }

# sleep_line BOX — "since_epoch reason idle_seconds" of a sleeper, or nothing.
sleep_line() { head -1 "$(sleep_file "$1")" 2>/dev/null || true; }

# sleep_record BOX REASON IDLE_S — written once the disk went back.
sleep_record() {
  mkdir -p "$(sleep_dir)/asleep" || return 1
  printf '%s %s %s\n' "$(date +%s)" "$2" "$3" >"$(sleep_file "$1").tmp.$$" \
    && mv -f "$(sleep_file "$1").tmp.$$" "$(sleep_file "$1")"
}

# sleep_clear BOX — it is awake: the record goes, and the wake is noted (its
# idleness counts from here).
sleep_clear() {
  rm -f "$(sleep_file "$1")" 2>/dev/null || true
  sleep_note_woke "$1"
}
sleep_note_woke() { mkdir -p "$(sleep_dir)/woke" 2>/dev/null && date +%s >"$(sleep_dir)/woke/$1"; }

# --- a fresh, clean drain (#993 r1) ---------------------------------------------
# A sleep restores the disk to the checkpoint, so it may go straight from the
# box's last drain only when nothing ran since that drain and that drain
# counted no tree holding work nowhere else. A stop without a drain (crew
# down --force, a host reboot, a guest that crashed) leaves no such proof,
# and tick_sleep then starts the box to drain and preserve first.
#
# drain/<box>   "epoch dirtytrees lockheld", written by every crew drain:
#               its record's ::dirtytrees (-1 when it has none: an older
#               engine, or could not tell) and ::lockheld (1 when the drain
#               took the box's duty lock and keeps it until the stop; a drain
#               right before a stop asks for that, CREW_DRAIN_HOLD=1).
# clean/<box>   "epoch", written right AFTER a stop that followed a drain
#               counting 0, that HELD the duty lock (#993 r2: no duty could
#               start between the count and the stop), within
#               SLEEP_CLEAN_DRAIN_S. Any other stop removes it.
#
# SLEEP_CLEAN_DRAIN_S is the window a stop must fall in, counted from the
# drain's START; the guest's hold (probe.sh's PROBE_HOLD_S) is asked for a
# minute longer, so inside the window the lock is always still held.
SLEEP_CLEAN_DRAIN_S=300
sleep_note_drain() { # BOX DIRTYTREES LOCKHELD [STARTED_AT]
  local d="${2:-}" h="${3:-0}" at="${4:-}"
  [[ "$d" =~ ^-?[0-9]+$ ]] || d=-1
  [ "$h" = 1 ] || h=0
  [[ "$at" =~ ^[0-9]+$ ]] || at="$(date +%s)"
  mkdir -p "$(sleep_dir)/drain" 2>/dev/null && printf '%s %s %s\n' "$at" "$d" "$h" >"$(sleep_dir)/drain/$1"
}
# sleep_hold_release_sh — the guest script that ends a stop's duty-lock hold
# (${TMPDIR:-/tmp}/.crew-stop-hold). The pid is killed only when it is alive,
# a holder's own (`sleep` or `flock`), the lock really is held (#993 r4), and
# this pid holds it: it keeps the lock file open (#993 r5). A stale pidfile is
# removed and nothing is killed.
sleep_hold_release_sh() {
  # shellcheck disable=SC2016  # expands inside the box
  printf '%s\n' 'f="${TMPDIR:-/tmp}/.crew-stop-hold"; dlock="${DUTY_DIR:-$HOME/duty}/.duty.lock"
pid="$(cat "$f" 2>/dev/null)"
case "$pid" in ""|*[!0-9]*) pid="" ;; esac
mine=0
if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
  c="$(cat "/proc/$pid/comm" 2>/dev/null || ps -o comm= -p "$pid" 2>/dev/null)"
  lk="$(readlink -f "$dlock" 2>/dev/null)"
  case "$c" in sleep|flock)
    if [ -n "$lk" ] && command -v flock >/dev/null 2>&1 && ! flock -n "$dlock" true 2>/dev/null; then
      for fd in "/proc/$pid/fd/"*; do [ "$(readlink "$fd" 2>/dev/null)" = "$lk" ] && mine=1; done
    fi ;;
  esac
fi
[ "$mine" = 1 ] && kill "$pid" 2>/dev/null
rm -f "$f"'
}

# sleep_drain_dirty BOX — the work BOX's last drain counted (-1: unknown).
sleep_drain_dirty() {
  local at d h
  [ -r "$(sleep_dir)/drain/$1" ] || { echo -1; return 0; }
  read -r at d h <"$(sleep_dir)/drain/$1" || { echo -1; return 0; }
  [[ "${d:-}" =~ ^-?[0-9]+$ ]] && echo "$d" || echo -1
}
# sleep_drain_held BOX — rc 0 when BOX's last drain holds its duty lock
# (taken within the hold's span).
sleep_drain_held() {
  local at d h
  [ -r "$(sleep_dir)/drain/$1" ] || return 1
  read -r at d h <"$(sleep_dir)/drain/$1" || return 1
  [[ "${at:-}" =~ ^[0-9]+$ ]] && [ "${h:-0}" = 1 ] && [ $(( $(date +%s) - at )) -le "$SLEEP_CLEAN_DRAIN_S" ]
}
# sleep_note_stop BOX DRAINED — a stop crew made just now. DRAINED=1 when the
# drain before it succeeded.
sleep_note_stop() {
  local at d h now
  now="$(date +%s)"
  rm -f "$(sleep_dir)/clean/$1" 2>/dev/null || true
  [ "${2:-0}" = 1 ] || return 0
  [ -r "$(sleep_dir)/drain/$1" ] || return 0
  read -r at d h <"$(sleep_dir)/drain/$1" || return 0
  [[ "${at:-}" =~ ^[0-9]+$ ]] && [ "${d:-}" = 0 ] && [ "${h:-0}" = 1 ] || return 0
  [ $((now - at)) -le "$SLEEP_CLEAN_DRAIN_S" ] || return 0
  mkdir -p "$(sleep_dir)/clean" 2>/dev/null && echo "$now" >"$(sleep_dir)/clean/$1"
}
# sleep_last_used BOX — epoch of the box's last start (incus last_used_at), or
# nothing when it cannot be read.
sleep_last_used() {
  local iso
  iso="$(box info "$1" --json 2>/dev/null </dev/null \
    | jq -r '(if type == "array" then .[0] else . end) | .last_used_at // empty' 2>/dev/null)"
  [ -n "$iso" ] || return 0
  case "$iso" in 0001-*) echo 0; return 0 ;; esac
  date -u -d "$iso" +%s 2>/dev/null || true
}
# sleep_drain_fresh BOX — rc 0 when the box's last stop was a clean drain and
# it has not started since.
sleep_drain_fresh() {
  local clean used
  clean="$(head -1 "$(sleep_dir)/clean/$1" 2>/dev/null || true)"
  [[ "$clean" =~ ^[0-9]+$ ]] || return 1
  used="$(sleep_last_used "$1")"
  [[ "$used" =~ ^[0-9]+$ ]] || return 1
  [ "$clean" -gt "$used" ]
}

# sleep_lock BOX — fd of a per-box lock held for a sleep, or for a start that
# would race one (#993 r1). Waits up to $2 seconds (0 = not at all); rc 1
# when it is held elsewhere. The holder closes the fd with: exec {fd}>&-
SLEEP_LOCK_FD=""
sleep_lock() {
  local fd
  mkdir -p "$(sleep_dir)/lock" 2>/dev/null || return 1
  exec {fd}>>"$(sleep_dir)/lock/$1" || return 1
  if [ "${2:-0}" -gt 0 ]; then flock -w "$2" "$fd" || { exec {fd}>&-; return 1; }
  else flock -n "$fd" || { exec {fd}>&-; return 1; }; fi
  SLEEP_LOCK_FD="$fd"
}
sleep_unlock() { [ -z "${SLEEP_LOCK_FD:-}" ] || exec {SLEEP_LOCK_FD}>&-; SLEEP_LOCK_FD=""; }
# sleep_start_refusal BOX WHAT — the refusal a start that does not wake (no
# write-back of its memory follows it) gives a sleeper, or a box whose sleep
# is in progress; rc 1 with the line, rc 0 and nothing otherwise. Only the
# tick's admission and `crew start` (the floor's Start) wake a sleeper: they
# write its memory back before its first duty (#993 r1).
sleep_start_refusal() {
  local line since
  if sleep_locked "$1"; then
    echo "  $1: REFUSED — a deep sleep of it is in progress: $2; try again in a minute"
    return 1
  fi
  sleep_is_asleep "$1" || return 0
  if sleep_diverged "$1"; then
    echo "  $1: REFUSED — its last wake from deep sleep found it had run without its memory: $2; crew disk restore-superseded $1 wakes it with the store's"
    return 1
  fi
  line="$(sleep_line "$1")"; since="${line%% *}"
  echo "  $1: REFUSED — deep asleep since $(date -u -d "@$since" +%Y-%m-%dT%H:%MZ 2>/dev/null || echo '?'): $2 this way, which would not write its memory back; crew start $1 (the floor's Start) or the host tick, on work, wakes it"
  return 1
}

# sleep_locked BOX — rc 0 when a sleep holds BOX's lock right now.
sleep_locked() {
  [ -e "$(sleep_dir)/lock/$1" ] || return 1
  ! flock -n "$(sleep_dir)/lock/$1" true 2>/dev/null
}

# --- a sleep that failed, a wake that diverged (#993 r2) ---------------------
#
# failed/<box>    "epoch reason…": the last attempt booted BOX to preserve and
#                 drain it, and a step failed (a tree that cannot be pushed, a
#                 secret, a drain, a duty that took the lock). The member is
#                 not tried again for DEEP_SLEEP_RETRY_AFTER (24h), so a box
#                 that always fails is neither booted every pass nor first in
#                 line every pass; the sentinel shows it (`sleep-failed`)
#                 until a sleep of it succeeds.
# diverged/<box>  "epoch dir": a sleeper's wake found it had already run a
#                 duty from its checkpoint, without its memory. The store's
#                 copy stays authoritative and held; the box is stopped,
#                 still asleep; what it ran with is set aside at <dir>. Its
#                 wakes are held, and the sentinel shows it (`sleep-diverged`),
#                 until `crew disk restore-superseded <box>`.
# superseded/     those set-aside copies, removed after
#                 SLEEP_SUPERSEDED_KEEP_DAYS (30).
SLEEP_SUPERSEDED_KEEP_DAYS=30
sleep_failed_note() { # BOX REASON
  mkdir -p "$(sleep_dir)/failed" 2>/dev/null \
    && printf '%s %s\n' "$(date +%s)" "$(printf '%s' "$2" | tr '\n' ' ' | cut -c1-400)" >"$(sleep_dir)/failed/$1"
}
sleep_failed_clear() { rm -f "$(sleep_dir)/failed/$1" 2>/dev/null || true; }
# sleep_failed_hold BOX — rc 0 and "since retry_at" while BOX's failed
# attempt is inside DEEP_SLEEP_RETRY_AFTER.
sleep_failed_hold() {
  local at _r after
  [ -r "$(sleep_dir)/failed/$1" ] || return 1
  read -r at _r <"$(sleep_dir)/failed/$1" || return 1
  [[ "${at:-}" =~ ^[0-9]+$ ]] || return 1
  after="$(sleep_seconds "$(policy_value DEEP_SLEEP_RETRY_AFTER)")" || after=86400
  [ $(( $(date +%s) - at )) -lt "$after" ] || return 1
  echo "$at $((at + after))"
}
sleep_diverged() { [ -s "$(sleep_dir)/diverged/$1" ]; }
sleep_diverged_note() { mkdir -p "$(sleep_dir)/diverged" 2>/dev/null && printf '%s %s\n' "$(date +%s)" "$2" >"$(sleep_dir)/diverged/$1"; }
sleep_diverged_clear() { rm -f "$(sleep_dir)/diverged/$1" 2>/dev/null || true; }
sleep_superseded_prune() {
  local d f _at keep keepers=""
  [ -d "$(sleep_dir)/superseded" ] || return 0
  # Never a copy a diverged member still points at: it is the only record of
  # what that box ran with, and its recovery reads it (#993 r3).
  for f in "$(sleep_dir)"/diverged/*; do
    [ -s "$f" ] || continue
    read -r _at keep <"$f" || continue
    keepers="$keepers"$'\n'"$keep"
  done
  while IFS= read -r d; do
    [ -n "$d" ] || continue
    ! grep -qxF -- "$d" <<<"$keepers" || continue
    rm -rf -- "$d" 2>/dev/null || true
  done < <(find "$(sleep_dir)/superseded" -mindepth 1 -maxdepth 1 -mtime +"$SLEEP_SUPERSEDED_KEEP_DAYS" 2>/dev/null)
}
# sleep_trouble_json — [{box, kind, since, reason, retry_at}] for the failed
# and the diverged, for `crew host --json`.
sleep_trouble_json() {
  local f b at rest retry after
  after="$(sleep_seconds "$(policy_value DEEP_SLEEP_RETRY_AFTER)" 2>/dev/null)" || after=86400
  {
    for f in "$(sleep_dir)"/failed/*; do
      [ -s "$f" ] || continue
      b="${f##*/}"; read -r at rest <"$f" || continue
      [[ "$at" =~ ^[0-9]+$ ]] || continue
      retry=$((at + after))
      jq -nc --arg b "$b" --argjson at "$at" --arg r "$rest" --argjson ra "$retry" \
        '{box: $b, kind: "sleep-failed", since: $at, reason: $r, retry_at: $ra}'
    done
    for f in "$(sleep_dir)"/diverged/*; do
      [ -s "$f" ] || continue
      b="${f##*/}"; read -r at rest <"$f" || continue
      [[ "$at" =~ ^[0-9]+$ ]] || continue
      jq -nc --arg b "$b" --argjson at "$at" --arg r "$rest" \
        '{box: $b, kind: "sleep-diverged", since: $at, reason: ("its wake found it ran without its memory; what it ran with is at " + $r + "; crew disk restore-superseded " + $b), retry_at: null}'
    done
  } | jq -sc . 2>/dev/null || echo '[]'
}

# sleep_seconds SPEC — seconds for 7d / 36h / 0; "never" and anything else
# that is not a duration are rc 1 (never sleeps).
sleep_seconds() {
  case "$1" in
    0) echo 0 ;;
    [1-9]*d) [[ "$1" =~ ^[1-9][0-9]{0,3}d$ ]] || return 1; echo $(( ${1%d} * 86400 )) ;;
    [1-9]*h) [[ "$1" =~ ^[1-9][0-9]{0,4}h$ ]] || return 1; echo $(( ${1%h} * 3600 )) ;;
    *) return 1 ;;
  esac
}

# sleep_token_of ROSTER BOX — the raw `sleep=` token on BOX's line, or nothing.
sleep_token_of() {
  awk -v box="$2" '
    $1 == box && $1 !~ /^#/ {
      for (i = 4; i <= NF; i++) if ($i ~ /^sleep=/) { print substr($i, 7); exit }
      exit
    }' "$1" 2>/dev/null
}

# sleep_after_of ROSTER BOX — BOX's threshold in seconds. Off is rc 1: its
# line says never or 0, or says what is not a duration (said by the caller,
# never read as a shorter one), or it has no token and DEEP_SLEEP_AFTER is 0.
# Off means off everywhere, the warn-ahead sleep of a pressed pool included
# (#993 r1).
sleep_after_of() {
  local tok s
  tok="$(sleep_token_of "$1" "$2")"
  if [ -n "$tok" ]; then
    [ "$tok" != never ] || return 1
    s="$(sleep_seconds "$tok")" || return 1
  else
    s="$(sleep_seconds "$(policy_value DEEP_SLEEP_AFTER)")" || return 1
  fi
  [ "$s" -gt 0 ] || return 1
  echo "$s"
}

# sleep_iso_epoch ISO — epoch seconds, or nothing.
sleep_iso_epoch() { date -u -d "$1" +%s 2>/dev/null || true; }

# sleep_idle_since BOX DIR DRY — the epoch BOX's idleness counts from (see the
# header). The first sighting is written outside a dry run.
sleep_idle_since() {
  local box="$1" dir="$2" dry="${3:-0}" last="" woke seen best=0 v
  last="$(CONFIG_DIR="$dir" store_py last-session --box "$box" 2>/dev/null | head -1)"
  [ -z "$last" ] || last="$(sleep_iso_epoch "$last")"
  woke="$(head -1 "$(sleep_dir)/woke/$box" 2>/dev/null || true)"
  seen="$(head -1 "$(sleep_dir)/seen/$box" 2>/dev/null || true)"
  if ! [[ "$seen" =~ ^[0-9]+$ ]]; then
    seen="$(date +%s)"
    [ "$dry" -eq 1 ] || { mkdir -p "$(sleep_dir)/seen" 2>/dev/null && echo "$seen" >"$(sleep_dir)/seen/$box"; }
  fi
  for v in "$last" "$woke" "$seen"; do
    [[ "$v" =~ ^[0-9]+$ ]] || continue
    [ "$v" -le "$best" ] || best="$v"
  done
  echo "$best"
}

# sleep_human SECONDS — 9d, 36h, 40m.
sleep_human() {
  local s="${1:-0}"
  if [ "$s" -ge 172800 ]; then echo "$((s / 86400))d"
  elif [ "$s" -ge 3600 ]; then echo "$((s / 3600))h"
  else echo "$((s / 60))m"; fi
}

# sleep_candidates DRY — one line per member that may sleep, the longest idle
# first: "idle_seconds after_seconds box fleet dir". after_seconds is -1 for a
# member deep sleep is off for (it is listed so the warn pass can say it held
# it). Running, held by the operator, a chair's, asleep already, or with a
# write-back owed: not listed.
sleep_candidates() {
  local dry="${1:-0}" id dir name now since after
  now="$(date +%s)"
  while IFS=$'\t' read -r id dir; do
    [ -n "$dir" ] || continue
    ! sched_is_chair "$id" || continue
    while read -r name; do
      [ -n "$name" ] || continue
      sleep_is_asleep "$name" && continue
      # A candidate of this very pass has work (sched_host_pass sets it).
      ! grep -qxF -- "$name" <<<"${SLEEP_SKIP_BOXES:-}" || continue
      # </dev/null on every outside call: this loop reads its own stdin (#48).
      [ "$(CONFIG_DIR="$dir" intent_of "$name" </dev/null)" = on-duty ] || continue
      [ "$(box_state "$name" </dev/null)" = stopped ] || continue
      [ -z "$(CONFIG_DIR="$dir" store_py memory-held --box "$name" 2>/dev/null </dev/null)" ] || continue
      # Its last attempt failed: not booted again until DEEP_SLEEP_RETRY_AFTER
      # (the sentinel shows why meanwhile).
      ! sleep_failed_hold "$name" >/dev/null </dev/null || continue
      since="$(sleep_idle_since "$name" "$dir" "$dry" </dev/null)"
      after="$(sleep_after_of "$dir/fleet.roster" "$name")" || after=-1
      printf '%s %s %s %s %s\n' "$((now - since))" "$after" "$name" "$id" "$dir"
    done <<<"$(roster_names_in "$dir")"
  done < <(sched_fleets) | sort -rn -k1,1
}

# sleep_pass DRY LEVEL — run by the disk guard's pass, every pass, ahead of
# the snapshot prune: a sleep loses nothing, a prune loses a rollback point.
# At any level a member past its own threshold sleeps; past the warn mark
# (critical included, and a held blind level) the longest idle sleep first
# down to DEEP_SLEEP_WARN_AFTER, and the warn-ahead sleeps stop once the pool
# reads back under the warn mark's margin. At most DEEP_SLEEP_PER_PASS.
# Sets SLEEP_SLEPT.
SLEEP_SLEPT=0
sleep_pass() {
  local dry="${1:-0}" level="${2:-ok}" cap warn_after idle after box _fleet dir why n=0 tried=0 pressed=0 t u w
  SLEEP_SLEPT=0
  [ "$dry" -eq 1 ] || sleep_superseded_prune
  cap="$(policy_value DEEP_SLEEP_PER_PASS)"
  [ "$cap" -gt 0 ] 2>/dev/null || return 0
  warn_after="$(sleep_seconds "$(policy_value DEEP_SLEEP_WARN_AFTER)")" || warn_after=0
  case "$level" in warn|critical) pressed=1 ;; esac
  while read -r idle after box _fleet dir; do
    [ -n "${box:-}" ] || continue
    [ "$n" -lt "$cap" ] || break
    why=""
    if [ "$after" -gt 0 ] && [ "$idle" -ge "$after" ]; then
      why="idle"
    elif [ "$pressed" -eq 1 ] && [ "$warn_after" -gt 0 ] && [ "$idle" -ge "$warn_after" ]; then
      if [ "$after" -lt 0 ]; then
        echo "  $box: idle $(sleep_human "$idle"), but deep sleep is off for it (sleep=never or 0 on its line, or DEEP_SLEEP_AFTER=0) — not deep-slept for the pool"
        continue
      fi
      why="pool-$level"
    fi
    [ -n "$why" ] || continue
    if [ "$dry" -eq 1 ]; then
      n=$((n + 1))
      echo "  $box: would be deep-slept ($why, idle $(sleep_human "$idle"))"
      continue
    fi
    # Only a sleep counts against the cap: an attempt that failed, or one
    # skipped this pass, hands its turn to the next member (#993 r2). The
    # attempts themselves are bounded too — twice the cap — so a pass that
    # meets many failures still ends.
    [ "$tried" -lt $((cap * 2)) ] || break
    tried=$((tried + 1))
    if CREW_SCHED_INTERNAL=1 CREW_FLEET_WALK=1 CREW_CONFIG_DIR="$dir" "$CREW_ROOT/cli/crew" tick --sleep "$box" "$why" "$idle" </dev/null; then
      SLEEP_SLEPT=$((SLEEP_SLEPT + 1)); n=$((n + 1))
    fi
    # A warn-ahead sleep stops once the pool is back under the margin; a
    # member past its own threshold sleeps whatever the pool says.
    if [ "$pressed" -eq 1 ]; then
      read -r t u _ <<<"$(disk_pool_read </dev/null || true)"
      read -r w _ <<<"$(disk_marks)"
      if [ -n "${t:-}" ] && [ $((u * 100 / t)) -lt $((w - DISK_HYSTERESIS_PTS)) ]; then pressed=0; fi
    fi
  done < <(sleep_candidates "$dry")
  return 0
}

# sleep_wakes_held N — the host pass's reason to hold a sleeper's wake this
# pass (N sleepers admitted already), or nothing.
sleep_wakes_held() {
  local cap
  cap="$(policy_value DEEP_SLEEP_WAKES_PER_PASS)"
  [ "$1" -ge "$cap" ] || return 0
  echo "deep sleep: $1 of $cap sleeper(s) woken this pass (DEEP_SLEEP_WAKES_PER_PASS) — a fleet waking at once is spread out; next pass"
}

# sleep_json — every sleeper on the host, for `crew host --json` and status:
# [{box, since, reason, idle_seconds}].
sleep_json() {
  local f b since why idle
  for f in "$(sleep_dir)"/asleep/*; do
    [ -s "$f" ] || continue
    b="${f##*/}"
    case "$b" in *.tmp.*) continue ;; esac
    read -r since why idle <"$f" || continue
    [[ "$since" =~ ^[0-9]+$ ]] || continue
    [[ "${idle:-}" =~ ^[0-9]+$ ]] || idle=null
    printf '{"box":"%s","since":%s,"reason":"%s","idle_seconds":%s}\n' "$b" "$since" "${why:-?}" "$idle"
  done | jq -sc . 2>/dev/null || echo '[]'
}
