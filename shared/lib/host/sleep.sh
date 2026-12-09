# shellcheck shell=bash
# shared/lib/host/sleep.sh — deep sleep (#993 B2, D8): cold storage for a
# member that has had no work for days.
#
# Disk scales with the fleets that are WORKING, not with every fleet on the
# host. A stopped box gives back its memory and its CPU, but not its disk:
# everything it wrote since its `armed` checkpoint stays on the pool. Deep
# sleep is the step that gives that back, and loses nothing on the way:
#
#   SLEEP  The member's memory is in the store already: the host tick drains a
#          box before every stop it makes (idle, evicted, held by the
#          operator). The store HOLDS it (memory-hold, the hold a reset takes),
#          and the box's disk goes back to its own `armed` checkpoint while it
#          is stopped. On btrfs that is the instance re-cloned from the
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

# sleep_after_of ROSTER BOX — BOX's threshold in seconds; 0 is off, and
# "never" (its line says so, or says what is not a duration: said by the
# caller, never read as a shorter one) is rc 1.
sleep_after_of() {
  local tok
  tok="$(sleep_token_of "$1" "$2")"
  if [ -n "$tok" ]; then
    [ "$tok" != never ] || return 1
    sleep_seconds "$tok" || return 1
    return 0
  fi
  sleep_seconds "$(policy_value DEEP_SLEEP_AFTER)"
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
# member whose line says never (it is listed so the warn pass can say it held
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
      # </dev/null on every outside call: this loop reads its own stdin (#48).
      [ "$(CONFIG_DIR="$dir" intent_of "$name" </dev/null)" = on-duty ] || continue
      [ "$(box_state "$name" </dev/null)" = stopped ] || continue
      [ -z "$(CONFIG_DIR="$dir" store_py memory-held --box "$name" 2>/dev/null </dev/null)" ] || continue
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
  local dry="${1:-0}" level="${2:-ok}" cap warn_after idle after box _fleet dir why n=0 pressed=0 t u w
  SLEEP_SLEPT=0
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
        echo "  $box: idle $(sleep_human "$idle"), but its roster line says sleep=never — not deep-slept for the pool"
        continue
      fi
      why="pool-$level"
    fi
    [ -n "$why" ] || continue
    n=$((n + 1))
    if [ "$dry" -eq 1 ]; then
      echo "  $box: would be deep-slept ($why, idle $(sleep_human "$idle"))"
      continue
    fi
    if CREW_SCHED_INTERNAL=1 CREW_FLEET_WALK=1 CREW_CONFIG_DIR="$dir" "$CREW_ROOT/cli/crew" tick --sleep "$box" "$why" "$idle" </dev/null; then
      SLEEP_SLEPT=$((SLEEP_SLEPT + 1))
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
