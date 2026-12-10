#!/usr/bin/env bash
# drill/deep-sleep.sh — deep sleep on a real host (#993 B2). OPERATOR-RUN, as
# root, on a box host with crew installed. Never inside a box.
#
#   sudo bash drill/deep-sleep.sh --box <member> [--fleet <id>] [--fill-mib N]
#
# <member> is a member ON DUTY with an `armed` checkpoint (crew reset --cut
# <member> takes one). Pick one whose work can wait ten minutes: the drill
# stops it, sleeps it and wakes it.
#
# 1. Brings the member up (crew start), writes N MiB (default 256) into its
#    guest, under ~/drill-deep-sleep, plus a ledger line under ~/duty, checks
#    a drain before a stop holds the guest's duty lock past its `box exec`
#    (and that the hold is released on ask), drains
#    it to the store (crew drain) and stops its box (box down: still ON DUTY,
#    the state a member is in when the tick stopped it for idleness).
# 2. Sleeps it now, through the guard's own hand (crew tick --sleep, the
#    internal verb the host pass runs), instead of waiting DEEP_SLEEP_AFTER.
#    The drill's own `box down` is no clean-stop proof, so the sleep takes the
#    safe path: it starts the box, pushes any tree holding work to a wip/ ref,
#    drains it and stops it before the restore (the drill checks it said so).
#    Checks: the record, `deep-sleep` in crew status, `asleep` in crew host
#    --json, the store's hold, and the disk back near its checkpoint (the fill
#    is gone from what the box holds).
# 3. Wakes it (crew start, which every wake route shares) and checks that
#    the record is gone, the hold is released, .memory-pending is lifted, the
#    drained ledger line is back in ~/duty, and the fill is not (the disk is
#    the checkpoint's).
# 4. Its first duty: runs ~/duty/bin/tick.sh once in the guest and checks the
#    duty log shows a run that did not skip for a missing memory.
#
# Every step prints PASS or FAIL; the exit status is the count of FAILs. CREW
# names the crew command (default: crew). The report is what the
# drills/<version>.md record quotes. Nothing is left behind but the member,
# awake, on duty, on its checkpoint's disk with its memory written back.
# shellcheck disable=SC2015  # pass/fail never fail
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"
# The one door into a box (#792): box_in enters as the agent on box 0.11.0 and
# later. A copy of this script with no shared/lib beside it keeps today's door.
if [ -r "$ROOT/shared/lib/box-entry.sh" ]; then
  # shellcheck disable=SC1091
  . "$ROOT/shared/lib/box-entry.sh"
else
  # shellcheck disable=SC2317  # reached only without shared/lib
  box_in() { local b="$1"; shift; box exec "$b" "$@"; }
fi

CREW="${CREW:-crew}"
BOX=""; FLEET=""; FILL_MIB=256; FAILS=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --box) BOX="${2:?--box needs a member}"; shift 2 ;;
    --fleet) FLEET="${2:?--fleet needs a fleet id}"; shift 2 ;;
    --fill-mib) FILL_MIB="${2:?--fill-mib needs a number}"; shift 2 ;;
    -h|--help) sed -n '2,30p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "deep-sleep drill: unknown argument '$1'" >&2; exit 2 ;;
  esac
done
[ -n "$BOX" ] || { echo "deep-sleep drill: --box <member> is required" >&2; exit 2; }
[[ "$FILL_MIB" =~ ^[1-9][0-9]{0,4}$ ]] || { echo "deep-sleep drill: --fill-mib takes a whole number of MiB" >&2; exit 2; }
[ "$(id -u)" -eq 0 ] || { echo "deep-sleep drill: run as root (the guard's internal verb keeps root's environment)" >&2; exit 2; }
[ ! -e /dev/incus/sock ] || { echo "deep-sleep drill: this is a guest; run it on the host" >&2; exit 2; }
for c in box jq python3 "$CREW"; do
  command -v "$c" >/dev/null || { echo "deep-sleep drill: $c is required" >&2; exit 2; }
done

pass() { echo "PASS $1"; }
fail() { echo "FAIL $1${2:+ — $2}"; FAILS=$((FAILS + 1)); }
crewf() { if [ -n "$FLEET" ]; then CREW_FLEET="$FLEET" "$CREW" "$@"; else "$CREW" "$@"; fi; }
inbox() { box_in "$BOX" -- bash -lc "$1" </dev/null 2>/dev/null | tr -d '\r'; }
# inbox_says WORD CMD — CMD in the guest printed the line WORD. The output is
# read whole, never piped into grep -q (a pipefail SIGPIPE false negative).
inbox_says() { local out; out="$(inbox "$2")"; grep -qx -- "$1" <<<"$out"; }
state() { box info "$BOX" --json 2>/dev/null | jq -r '(if type == "array" then .[0] else . end) | (.status // .state.status // "?") | ascii_downcase'; }
used() { crewf disk --json 2>/dev/null | jq -r --arg b "$BOX" '.boxes[] | select(.box == $b) | .used_bytes // 0'; }
indent() { while IFS= read -r l; do printf '  | %s\n' "$l"; done <<<"$1"; }
MARK="drill-$(date +%s)"

# 1. Up, filled, drained, stopped on duty.
crewf status "$BOX" >/dev/null 2>&1 || { echo "deep-sleep drill: no member named $BOX (crew status lists the roster)" >&2; exit 2; }
crewf start "$BOX" >/dev/null 2>&1 || true
[ "$(state)" = running ] && pass up || { fail up "the box is $(state) after crew start"; exit "$FAILS"; }
inbox_says ok "mkdir -p ~/drill-deep-sleep && head -c $((FILL_MIB * 1048576)) /dev/urandom >~/drill-deep-sleep/fill && sync && echo ok" \
  && pass "fill ${FILL_MIB}MiB" || fail fill "could not write into the guest"
inbox_says ok "mkdir -p ~/duty && printf '%s %s\n' 'drill/deep-sleep#1' '$MARK' >>~/duty/.seen-drill && echo ok" \
  && pass ledger-line || fail ledger-line "could not write ~/duty/.seen-drill"
crewf disk trim "$BOX" >/dev/null 2>&1 || true
# The hold a drain before a stop takes (#993 r2), across a real `box exec`:
# the guest's duty lock is held after the exec returns, and released on ask.
CREW_DRAIN_HOLD=1 crewf drain "$BOX" >/dev/null 2>&1 || true
inbox_says held 'flock -n ~/duty/.duty.lock true && echo free || echo held' \
  && pass drain-holds-the-duty-lock || fail drain-holds-the-duty-lock "the guest's duty lock is free after a holding drain (setsid/flock across box exec?)"
# shellcheck disable=SC2016  # expands inside the box
inbox_says free 'f="${TMPDIR:-/tmp}/.crew-stop-hold"; [ -s "$f" ] && kill "$(cat "$f")"; rm -f "$f"; sleep 1; flock -n ~/duty/.duty.lock true && echo free' \
  && pass drain-hold-released || fail drain-hold-released "the guest's duty lock is still held after the release"
crewf drain "$BOX" >/dev/null 2>&1 && pass drained || fail drained "crew drain $BOX failed"
box down "$BOX" </dev/null >/dev/null 2>&1 || true
[ "$(state)" = stopped ] && pass stopped || { fail stopped "the box is $(state)"; exit "$FAILS"; }
BEFORE="$(used)"

# 2. Asleep.
OUT="$(CREW_SCHED_INTERNAL=1 CREW_FLEET_WALK=1 crewf tick --sleep "$BOX" drill 0 2>&1)"; RC=$?
indent "$OUT"
[ "$RC" -eq 0 ] && grep -q "deep-slept (drill" <<<"$OUT" && pass slept || { fail slept "rc $RC"; exit "$FAILS"; }
grep -q "its last stop was not a clean drain" <<<"$OUT" && pass safe-path-drained-first || fail safe-path-drained-first "a stop the drill made by hand must not count as a clean drain"
crewf status 2>/dev/null | grep -E "^$BOX +deep-sleep " >/dev/null && pass status-says-deep-sleep || fail status-says-deep-sleep
crewf host --json 2>/dev/null | jq -e --arg b "$BOX" 'any(.asleep[]; .box == $b)' >/dev/null && pass host-json-asleep || fail host-json-asleep
# The dry-run tick reads the store's hold (read-only: nothing is started).
DRY="$(crewf tick --dry-run 2>/dev/null)"
[ "$(grep -F "$BOX: deep asleep since" <<<"$DRY" | grep -c "its memory is held in the store")" -gt 0 ] \
  && pass memory-held || fail memory-held "a dry-run tick does not say its memory is held"
AFTER="$(used)"
if [[ "$BEFORE" =~ ^[0-9]+$ ]] && [[ "$AFTER" =~ ^[0-9]+$ ]] && [ $((BEFORE - AFTER)) -ge $((FILL_MIB * 1048576 / 2)) ]; then
  pass "disk-back-to-armed ($BEFORE -> $AFTER bytes)"
else
  fail disk-back-to-armed "the box held $BEFORE bytes before and $AFTER after (the fill was ${FILL_MIB}MiB)"
fi

# 3. Awake, its memory back.
OUT="$(crewf start "$BOX" 2>&1)"; RC=$?
indent "$OUT"
[ "$RC" -eq 0 ] && grep -q "awake from deep sleep" <<<"$OUT" && pass woke || fail woke "rc $RC"
crewf host --json 2>/dev/null | jq -e --arg b "$BOX" 'any(.asleep[]; .box == $b) | not' >/dev/null && pass record-cleared || fail record-cleared
[ -z "$(inbox 'ls ~/duty/.memory-pending 2>/dev/null')" ] && pass memory-pending-lifted || fail memory-pending-lifted
SEEN="$(inbox 'cat ~/duty/.seen-drill 2>/dev/null')"
grep -qF "$MARK" <<<"$SEEN" && pass ledger-written-back || fail ledger-written-back "the drained line is not in ~/duty/.seen-drill"
[ -z "$(inbox 'ls ~/drill-deep-sleep/fill 2>/dev/null')" ] && pass fill-gone || fail fill-gone "the disk is not the checkpoint's"

# 4. Its first duty.
inbox 'timeout 600 ~/duty/bin/tick.sh >/dev/null 2>&1; true' >/dev/null
LOGTAIL="$(inbox 'tail -40 ~/duty/duty.log 2>/dev/null')"
grep -q "duty run start" <<<"$LOGTAIL" && pass first-duty-ran || fail first-duty-ran "no 'duty run start' in the last 40 lines of duty.log"
grep -q "memory restore did not arrive\|.memory-pending stands" <<<"$LOGTAIL" \
  && fail first-duty-had-its-memory "the duty log says it ran (or waited) without its memory" || pass first-duty-had-its-memory
inbox 'sed -i "/'"$MARK"'/d" ~/duty/.seen-drill 2>/dev/null; [ -s ~/duty/.seen-drill ] || rm -f ~/duty/.seen-drill' >/dev/null

echo "deep-sleep drill: $FAILS failure(s)"
exit "$FAILS"
