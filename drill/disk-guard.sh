#!/usr/bin/env bash
# drill/disk-guard.sh — the disk guard on a real host (#993). OPERATOR-RUN, as
# root, on a box host with crew installed. Never inside a box: it makes an
# incus storage pool.
#
#   sudo bash drill/disk-guard.sh [--trim-box <box>] [--keep]
#
# 1. Makes a small btrfs test pool (crew-drill-disk, 4GiB, loop-backed) and
#    points the guard at it with CREW_DISK_POOL, so no real pool is filled.
# 2. Fills it from the host with fallocate, in three steps, and reads
#    `crew disk --json` at each: ~50% reads ok, ~80% warn, ~93% critical.
# 3. At critical: the sentinel's disk detector (floor/disk.py) gives both
#    disk-warn and disk-critical, the critical one needing a human; and
#    `crew tick --dry-run` says nothing is admitted (a dry run: it prunes and
#    starts nothing, it only says what it would).
# 4. --trim-box <box>: a running member of yours. 1GiB is written in its
#    guest, deleted, and `crew disk trim <box>` must give at least half of it
#    back to the box's real pool. Without it, the trim leg is skipped and said.
# 5. Removes the fill and the test pool (--keep leaves them for a look).
#
# Every step prints PASS or FAIL; the exit status is the count of FAILs.
# CREW names the crew command (default: crew). The report is what the
# drills/<version>.md record quotes.
# shellcheck disable=SC2015,SC2317  # pass/fail never fail; cleanup runs from the EXIT trap
set -uo pipefail

CREW="${CREW:-crew}"
POOL="${DRILL_DISK_POOL:-crew-drill-disk}"
SIZE="${DRILL_DISK_SIZE:-4GiB}"
TRIM_BOX=""; KEEP=0; FAILS=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --trim-box) TRIM_BOX="${2:?--trim-box needs a box}"; shift 2 ;;
    --keep) KEEP=1; shift ;;
    -h|--help) sed -n '2,24p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "disk-guard drill: unknown argument '$1'" >&2; exit 2 ;;
  esac
done
[ "$(id -u)" -eq 0 ] || { echo "disk-guard drill: run as root (it makes an incus storage pool)" >&2; exit 2; }
[ ! -e /dev/incus/sock ] || { echo "disk-guard drill: this is a guest; run it on the host" >&2; exit 2; }
for c in incus jq python3 fallocate "$CREW"; do
  command -v "$c" >/dev/null || { echo "disk-guard drill: $c is required" >&2; exit 2; }
done

pass() { echo "PASS $1"; }
fail() { echo "FAIL $1${2:+ — $2}"; FAILS=$((FAILS + 1)); }
crewp() { env CREW_DISK_POOL="$POOL" "$CREW" "$@"; }
MNT="${INCUS_DIR:-/var/lib/incus}/storage-pools/$POOL"
CREW_ROOT="$(dirname "$(dirname "$(readlink -f "$(command -v "$CREW")")")")"

cleanup() {
  [ "$KEEP" -eq 0 ] || { echo "kept: pool $POOL, fill under $MNT"; return 0; }
  rm -f "$MNT"/drill-fill.* 2>/dev/null || true
  incus storage delete "$POOL" >/dev/null 2>&1 || echo "note: incus storage delete $POOL did not complete"
}
trap cleanup EXIT

incus storage show "$POOL" >/dev/null 2>&1 && { echo "disk-guard drill: a pool named $POOL exists already; remove it or set DRILL_DISK_POOL" >&2; trap - EXIT; exit 2; }
incus storage create "$POOL" btrfs size="$SIZE" >/dev/null || { echo "disk-guard drill: could not make the test pool" >&2; exit 2; }
[ -d "$MNT" ] || { fail pool-mounted "no $MNT"; exit "$FAILS"; }

total() { incus storage info "$POOL" --bytes | awk -F': *' 'tolower($1) ~ /total space/ { print $2; exit }'; }
TOTAL="$(total)"
fill_to() { # PCT — grow the fill until the pool reads at least PCT% used
  local i=0 used
  while :; do
    used="$(incus storage info "$POOL" --bytes | awk -F': *' 'tolower($1) ~ /space used/ { print $2; exit }')"
    [ $((used * 100 / TOTAL)) -lt "$1" ] || return 0
    i=$((i + 1)); [ "$i" -le 64 ] || return 1
    fallocate -l $((TOTAL / 50)) "$MNT/drill-fill.$1.$i" || return 1
    sync; btrfs filesystem sync "$MNT" >/dev/null 2>&1 || true
  done
}
level_at() { # PCT WANT
  fill_to "$1" || { fail "fill-to-$1" "fallocate could not reach ${1}%"; return; }
  local s lvl
  s="$(crewp disk --json 2>/dev/null)"
  lvl="$(jq -r '.level' <<<"$s" 2>/dev/null)"
  if [ "$lvl" = "$2" ]; then pass "level-at-${1}pct-is-$2 ($(jq -r '.pool.pct' <<<"$s")% used)"
  else fail "level-at-${1}pct-is-$2" "read '$lvl': $(jq -c '.pool' <<<"$s" 2>/dev/null)"; fi
}

echo "== the test pool $POOL ($SIZE) at $MNT"
level_at 50 ok
level_at 80 warn
level_at 93 critical

# `crew disk` names its state dir in its last line: [--record <state>/disk].
STATE="$(crewp disk 2>/dev/null | sed -n 's/.*\[--record \([^]]*\)\].*/\1/p' | tail -1)"
if [ -n "$STATE" ] && [ -f "$STATE/survey.json" ]; then
  F="$(python3 "$CREW_ROOT/fleet-floor/server/floor/disk.py" findings --state "$(dirname "$STATE")")"
  [ "$(jq '[.[] | select(.kind == "disk-critical" and .severity == "critical" and .human == true)] | length' <<<"$F")" = 1 ] \
    && pass sentinel-disk-critical-needs-a-human || fail sentinel-disk-critical-needs-a-human "$F"
  [ "$(jq '[.[] | select(.kind == "disk-warn")] | length' <<<"$F")" = 1 ] \
    && pass sentinel-disk-warn-open-beside-it || fail sentinel-disk-warn-open-beside-it "$F"
else
  fail sentinel-survey-written "no survey.json under '${STATE:-?}'"
fi

T="$(crewp tick --dry-run 2>&1)"
grep -q 'past its critical mark: nothing is admitted' <<<"$T" \
  && pass tick-at-critical-admits-nothing || fail tick-at-critical-admits-nothing "$(grep -m3 '^disk\|held' <<<"$T")"
if grep -q ': starting why=' <<<"$T"; then fail tick-at-critical-starts-no-box "$(grep -m3 ': starting why=' <<<"$T")"
else pass tick-at-critical-starts-no-box; fi

rm -f "$MNT"/drill-fill.* ; sync; btrfs filesystem sync "$MNT" >/dev/null 2>&1 || true
[ "$(crewp disk --json | jq -r '.level')" = ok ] && pass level-back-to-ok-after-the-fill-goes || fail level-back-to-ok-after-the-fill-goes

if [ -n "$TRIM_BOX" ]; then
  echo "== trim: $TRIM_BOX on its own pool"
  real="$("$CREW" disk --json | jq -r '.pool.name')"
  used() { incus storage info "$real" --bytes | awk -F': *' 'tolower($1) ~ /space used/ { print $2; exit }'; }
  box incus "$TRIM_BOX" -- exec "{}" -- sh -c 'dd if=/dev/urandom of=/var/tmp/drill-trim bs=1M count=1024 status=none && sync && rm -f /var/tmp/drill-trim && sync' </dev/null \
    || fail trim-write "could not write in $TRIM_BOX"
  before="$(used)"
  if "$CREW" disk trim "$TRIM_BOX"; then pass trim-runs; else fail trim-runs; fi
  sleep 5; after="$(used)"
  gave=$((before - after))
  [ "$gave" -ge $((512 * 1024 * 1024)) ] && pass "trim-gives-space-back ($((gave / 1048576)) MiB)" \
    || fail trim-gives-space-back "pool used $before → $after (is discard passed to the VM disk?)"
else
  echo "SKIP trim — pass --trim-box <a running member> to drill it"
fi

echo
echo "disk-guard drill: $FAILS failed"
exit "$FAILS"
