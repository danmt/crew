#!/usr/bin/env bash
# crew-outbox-watch.sh — the box's half of the outbox bus (#984).
#
# The host's collector (fleet-floor/server/floor/bus.py) runs this, one per
# awake member, through the one door into a box (`box exec`, as the agent),
# and keeps it running for as long as the box is up. The box opens nothing:
# the stream is the host's exec, read on its stdout and answered on its stdin.
#
# OUT (stdout), one line each:
#   HELLO crew-outbox-watch 1        once, first
#   MSG <id> <base64 of the file>    a message in outbox/new/
#   BIG <id> <bytes>                 a file in outbox/new/ past the bus's cap
#                                    (64 KiB, the host's own number): its size,
#                                    not its bytes
#   REPLIED <id>                     a reply the host sent is in inbox/new/
#   TICK                             the stream is alive (every few seconds)
#
# IN (stdin), one line each:
#   ACK <id>                         the host stored <id>: move it new/ → cur/
#   REPLY <id> <base64>              write inbox/tmp/<id>, rename into inbox/new/
#
# NOTHING IS LOST across sleep or restart: every pass scans outbox/new/ from
# the top, so a message posted while the box slept, or while no watcher ran,
# or that the host read and never acked (it died between storing and acking),
# is sent again. The host's store is idempotent on (box, id), so a message
# sent twice is stored once and acked again. A message already sent and not
# yet acked is re-sent after CREW_BUS_REEMIT_S (30 s).
#
# Between passes it waits on inotify (`inotifywait`, inotify-tools) for the
# next arrival in new/, at most CREW_BUS_RESCAN_S (5 s); a box without
# inotify-tools polls every CREW_BUS_POLL_S (1 s) instead.
set -uo pipefail
# The C locale, so [A-Za-z0-9] in id_ok/name_ok means ASCII and nothing else:
# under a UTF-8 locale `é1` would match, be sent, be refused by the host as
# malformed, and be sent again forever.
export LC_ALL=C
DUTY_DIR="${DUTY_DIR:-$HOME/duty}"
OUTBOX="$DUTY_DIR/outbox"
INBOX="$DUTY_DIR/inbox"
RESCAN_S="${CREW_BUS_RESCAN_S:-5}"
REEMIT_S="${CREW_BUS_REEMIT_S:-30}"
POLL_S="${CREW_BUS_POLL_S:-1}"
# Fixed, and the same number as floor/bus.py's MAX_BYTES: a box-side knob
# could only disagree with the host that judges.
MAX_BYTES=65536

for box_dir in "$OUTBOX" "$INBOX"; do
  for d in tmp new cur; do mkdir -p "$box_dir/$d" || exit 1; done
done

# Two writers share stdout (the scanner below and the reply handler), and a
# MSG line is longer than a pipe writes atomically: each line is written under
# one lock so lines never interleave.
# The lock is THIS watcher's own (`.watch.lock.<pid>`): a watcher left over
# from a connection a sleep half-closed may sit blocked in printf holding its
# lock until it dies, and a shared lock would keep the new watcher from saying
# even HELLO. Locks of watchers no longer running are swept at start.
LOCK="$OUTBOX/.watch.lock.$$"
for old_lock in "$OUTBOX"/.watch.lock.*; do
  [ -e "$old_lock" ] || continue
  old_pid="${old_lock##*.}"
  case "$old_pid" in *[!0-9]*|'') continue ;; esac
  kill -0 "$old_pid" 2>/dev/null || rm -f -- "$old_lock"
done
say() { { flock 9; printf '%s\n' "$*"; } 9>>"$LOCK"; }

# An id is the file name crew-post.sh gives: nothing else in new/ is a message
# (a dotfile, an editor's leftover), and nothing the host sends back may name
# a path outside the maildir. A message id is at most 121 characters, so the
# `<id>.reply` its answer is named with is still a name (128).
id_ok() { [[ "$1" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$ ]]; }
name_ok() { [[ "$1" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$ ]]; }

scan_loop() {
  local f n b64 size now last_tick=0 k
  local -A sent=()
  while :; do
    now="$(date +%s)"
    for f in "$OUTBOX/new"/*; do
      [ -f "$f" ] || continue
      n="${f##*/}"
      id_ok "$n" || continue
      if [ -n "${sent[$n]:-}" ] && [ $((now - sent[$n])) -lt "$REEMIT_S" ]; then continue; fi
      # Moved to cur/ by an ack between the glob and this read: skip it.
      size="$(stat -c %s -- "$f" 2>/dev/null)" || continue
      if [ "$size" -gt "$MAX_BYTES" ]; then
        say "BIG $n $size" || exit 0
      else
        b64="$(base64 -w0 <"$f" 2>/dev/null)" || continue
        say "MSG $n $b64" || exit 0     # the host is gone
      fi
      sent[$n]="$now"
    done
    for k in "${!sent[@]}"; do [ -e "$OUTBOX/new/$k" ] || unset "sent[$k]"; done
    if [ $((now - last_tick)) -ge "$RESCAN_S" ]; then
      say "TICK" || exit 0
      last_tick="$now"
    fi
    if command -v inotifywait >/dev/null 2>&1; then
      # 0 is an arrival and 2 the timeout; anything else (the watch limit
      # reached, the directory gone) is a wait that did not happen, so poll.
      inotifywait -qq -t "$RESCAN_S" -e moved_to -e close_write "$OUTBOX/new" >/dev/null 2>&1
      case $? in 0|2) ;; *) sleep "$POLL_S" ;; esac
    else
      sleep "$POLL_S"
    fi
  done
}

say "HELLO crew-outbox-watch 1"
scan_loop &
scanner=$!
trap 'kill "$scanner" 2>/dev/null; rm -f -- "$LOCK"' EXIT

while IFS= read -r line; do
  case "$line" in
    "ACK "*)
      n="${line#ACK }"
      id_ok "$n" || continue
      [ -f "$OUTBOX/new/$n" ] && mv -f -- "$OUTBOX/new/$n" "$OUTBOX/cur/$n"
      ;;
    "REPLY "*)
      rest="${line#REPLY }"
      n="${rest%% *}"
      b64="${rest#* }"
      name_ok "$n" || continue
      # Delivered already (the host died before it read REPLIED): say so again
      # and write nothing — a reply the agent has read is not put back in new/.
      if [ ! -e "$INBOX/new/$n" ] && [ ! -e "$INBOX/cur/$n" ]; then
        if ! printf '%s' "$b64" | base64 -d >"$INBOX/tmp/$n" 2>/dev/null; then
          rm -f -- "$INBOX/tmp/$n"; continue
        fi
        mv -f -- "$INBOX/tmp/$n" "$INBOX/new/$n" || { rm -f -- "$INBOX/tmp/$n"; continue; }
      fi
      say "REPLIED $n"
      ;;
  esac
done
exit 0
