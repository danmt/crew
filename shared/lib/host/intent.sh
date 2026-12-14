# shared/lib/host/intent.sh — a member's intent: what the OPERATOR wants of it
# (#898). One file per member, `<config>/store/intent/<box>`, whose first word
# is the intent and whose rest is when and by whom:
#
#   stopped  <ts> <actor> [stopping]   held off. Keeps its claims. Only Start
#                                      lifts it. `stopping` while the box still
#                                      finishes the run it was in.
#   paused   <ts> <actor>              frozen where it was (`incus pause`);
#                                      Resume continues the same session.
#   off-duty <ts> <actor>              unhired: claims handed back, cron
#                                      disarmed, box stopped and kept.
#
# No file is ON DUTY: the host tick may wake it. The tick obeys this and
# nothing else — it never starts a member that is not on duty, so a stop the
# operator chose is never read as the tick's own sleep (asleep).
#
# The pre-#898 pause marker, `<config>/store/paused/<box>`, held a member off
# exactly as `stopped` does now; it is read as `stopped` so a fleet paused
# before the upgrade stays held, and every write here removes it.
#
# Sourced by cli/crew; the floor reads the same files (floor/intent.py), so
# the console, the CLI and the tick read one fact.
#
# shellcheck shell=bash

INTENTS="stopped paused off-duty"

intent_dir()  { printf '%s/store/intent' "$CONFIG_DIR"; }
intent_file() { printf '%s/%s' "$(intent_dir)" "$1"; }
intent_legacy_file() { printf '%s/store/paused/%s' "$CONFIG_DIR" "$1"; }

# intent_of BOX — on-duty | stopped | paused | off-duty. An unreadable or
# unknown word reads as `stopped`: a file someone wrote means "hold it", and
# holding is the answer that spends nothing.
intent_of() {
  local f w
  f="$(intent_file "$1")"
  if [ -e "$f" ]; then
    read -r w _ <"$f" 2>/dev/null || w="" # Decision-path empty fallback: an unreadable intent file reads as stopped just below, the answer that holds
    case " $INTENTS " in *" $w "*) printf '%s\n' "$w" ;; *) printf 'stopped\n' ;; esac
    return 0
  fi
  [ ! -e "$(intent_legacy_file "$1")" ] || { printf 'stopped\n'; return 0; }
  printf 'on-duty\n'
}

# intent_line BOX — the whole record, or nothing when on duty.
intent_line() {
  local f
  f="$(intent_file "$1")"
  if [ -e "$f" ]; then head -1 "$f" 2>/dev/null; return 0; fi
  [ ! -e "$(intent_legacy_file "$1")" ] || printf 'stopped %s - (paused before #898)\n' "$(head -1 "$(intent_legacy_file "$1")" 2>/dev/null)"
}

# intent_held BOX — rc 0 when the operator holds it off (any intent but on duty).
intent_held() { [ "$(intent_of "$1")" != on-duty ]; }

# intent_set BOX INTENT [FLAG] — written atomically; the legacy marker goes.
intent_set() {
  local box="$1" what="$2" flag="${3:-}" dir tmp actor
  case " $INTENTS " in *" $what "*) ;; *) echo "intent: unknown intent '$what'" >&2; return 2 ;; esac
  dir="$(intent_dir)"; mkdir -p "$dir" || return 1
  actor="${CREW_ACTOR:-${SUDO_USER:-${USER:-$(id -un 2>/dev/null || echo '?')}}}"
  tmp="$(mktemp "$dir/.intent.XXXXXX")" || return 1
  if ! printf '%s %s %s%s\n' "$what" "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "${actor// /_}" "${flag:+ $flag}" >"$tmp" \
     || ! mv -f "$tmp" "$(intent_file "$box")"; then
    rm -f "$tmp"; return 1
  fi
  rm -f "$(intent_legacy_file "$box")"
}

# intent_clear BOX — back on duty.
intent_clear() { rm -f "$(intent_file "$1")" "$(intent_legacy_file "$1")"; }

# intent_stopping BOX — rc 0 while a graceful Stop waits for the run to end.
intent_stopping() {
  local w flag
  [ -e "$(intent_file "$1")" ] || return 1
  read -r w _ _ flag _ <"$(intent_file "$1")" 2>/dev/null || return 1
  [ "$w" = stopped ] && [ "$flag" = stopping ]
}

# --- the light hold: no new claims (#1013) ---------------------------------------
# `<config>/store/hold/<box>`: `no-new-claims <ts> <actor>`. Not an intent:
# the member stays ON DUTY — awake, woken for the work it already holds
# (rounds, red checks, its parked waits), finishing its current task — and
# only claims nothing new. Kept apart from the intent file on purpose: every
# reader of intent_of reads "not on duty" as "held off, not woken", and this
# member must be woken. `crew finish` sets it; `crew start` lifts it, as it
# lifts a stop. The box reads it as `hold no-new-claims` in its staged
# task-orders.txt (shared/lib/host/tasks.sh).
claims_hold_file() { printf '%s/store/hold/%s' "$CONFIG_DIR" "$1"; }
# claims_hold_of BOX — `no-new-claims`, or nothing. The file's presence is the
# hold: one someone wrote means "hold", as an unreadable intent file does.
claims_hold_of() {
  [ ! -e "$(claims_hold_file "$1")" ] || printf 'no-new-claims\n'
}
claims_hold_set() {
  local dir actor tmp
  dir="$CONFIG_DIR/store/hold"; mkdir -p "$dir" || return 1
  actor="${CREW_ACTOR:-${SUDO_USER:-${USER:-$(id -un 2>/dev/null || echo '?')}}}"
  tmp="$(mktemp "$dir/.hold.XXXXXX")" || return 1
  if ! printf 'no-new-claims %s %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "${actor// /_}" >"$tmp" \
     || ! mv -f "$tmp" "$(claims_hold_file "$1")"; then
    rm -f "$tmp"; return 1
  fi
}
claims_hold_clear() { rm -f "$(claims_hold_file "$1")"; }
# claims_hold_note BOX — the hold in one sentence, or nothing.
claims_hold_note() {
  [ -n "$(claims_hold_of "$1")" ] || return 0
  echo "no new claims since $(awk '{print $2}' "$(claims_hold_file "$1")" 2>/dev/null) — it finishes what it holds; Start lifts it"
}

# --- credentials the operator removed (#898) ------------------------------------
# `<config>/store/logout/<box>.<svc>`: a service whose login the operator
# removed. While it stands the tick does not wake the member (it would spend a
# start to fail at login), and a box that was off when the removal was asked
# gets it on its next start, before any duty runs (`owed` until then,
# `applied` once it has). Setting the service again
# (crew login, the pool) lifts it.
logout_file() { printf '%s/store/logout/%s.%s' "$CONFIG_DIR" "$1" "$2"; }
logout_mark() {
  mkdir -p "$CONFIG_DIR/store/logout" || return 1
  printf '%s %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "${3:-owed}" >"$(logout_file "$1" "$2")"
}
logout_lift() { rm -f "$(logout_file "$1" "$2")"; }
# logout_services BOX — the services removed, space-separated ("" for none).
logout_services() {
  local f out="" svc
  for f in "$CONFIG_DIR/store/logout/$1".*; do
    [ -e "$f" ] || continue
    svc="${f##*.}"; out="$out $svc"
  done
  printf '%s' "${out# }"
}
# logout_owed BOX — the services whose removal has not reached the box yet.
logout_owed() {
  local f out="" w
  for f in "$CONFIG_DIR/store/logout/$1".*; do
    [ -e "$f" ] || continue
    read -r _ w _ <"$f" 2>/dev/null || w=owed
    [ "$w" = applied ] || out="$out ${f##*.}"
  done
  printf '%s' "${out# }"
}

# restage_note BOX — its re-stage with its fleet's repository (#1014) in one
# phrase, word for word the floor's (floor/intent.py restage_note()), or
# nothing: owed with its may-pass failures in a row, or failed and why.
restage_note() {
  local f st n why
  f="${CONFIG_DIR:-.}/store/restage-owed/$1"
  [ -f "$f" ] || return 0
  st="$(sed -n '1p' "$f" 2>/dev/null)"; why="$(sed -n '2p' "$f" 2>/dev/null)"; n="$(sed -n '3p' "$f" 2>/dev/null)"
  case "$n" in ''|*[!0-9]*) n=0 ;; esac
  case "$st" in
    failed) echo "re-stage failed — $why" ;;
    owed)
      if [ "$n" -gt 0 ]; then echo "re-stage owed — failed $n time(s) in a row: $why"
      else echo "re-stage owed — made at its next start"; fi ;;
  esac
}

# intent_note BOX — the operator's hold in one sentence, word for word the
# floor's (floor/intent.py note()), or nothing when on duty; a re-stage it
# owes is added (#1028 r8 C), whatever the hold. The two consoles describing
# one member differently is the defect, not the wording.
intent_note() {
  local base rn
  base="$(intent_note_base "$1")"
  [ -n "$base" ] || return 0
  rn="$(restage_note "$1")"
  case "$base" in "held by the host: not re-staged"*) rn="" ;; esac
  printf '%s\n' "$base${rn:+ · $rn}"
}
intent_note_base() {
  local w ts
  w="$(intent_of "$1")"
  ts="$(intent_line "$1" | awk '{print $2}')"
  case "$w" in
    stopped)
      if [ "$(intent_line "$1" | awk '{print $3}')" = "host(#1014)" ]; then
        # The host's hold (#1014), and a re-stage that failed, with its reason.
        local why
        why="$(sed -n '2p' "${CONFIG_DIR:-.}/store/restage-owed/$1" 2>/dev/null)"
        if [ -n "$why" ]; then echo "held by the host: not re-staged with its fleet's repository — $why"
        elif intent_stopping "$1"; then echo "stopping, held by the host until its fleet's repository is settled (#1014)"
        else echo "held by the host until its fleet's repository is settled (#1014)"; fi
      elif intent_stopping "$1"; then echo "stopping by operator — finishing its run, then stopped"
      else echo "stopped by operator — Start lifts it"; fi ;;
    paused) echo "paused by operator${ts:+ since $ts} — Resume continues it" ;;
    off-duty)
      if intent_stopping "$1"; then echo "going off duty — finishing its run, then its claims go back"
      else echo "off duty — Hire puts it back"; fi ;;
  esac
}
