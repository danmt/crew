#!/usr/bin/env bash
# wait-for.sh — the wait idiom, owned by the engine (#760; discussion #527).
#
#   wait-for.sh checks <owner/repo> <pr-number> [--timeout <s>]
#   wait-for.sh pid <pid> [--timeout <s>]
#   wait-for.sh reply <message-id> [--timeout <s>]
#
# A session that must wait for its pull request's checks, or for a command it
# started, calls this instead of composing a poll of its own: the one a
# reviewer composed — `until ! pgrep -f "<pattern>"` — matched its own shell
# and never returned (78 minutes, no verdict). This polls a fact, never a
# command line, and returns when the fact holds or the budget runs out.
#
# `reply` waits for the host's answer to an outbox message (`crew-post.sh`
# prints its id): `$DUTY_DIR/inbox/new/<id>.reply`, printed when it lands.
# Its default budget is 300 s and it looks every 5 s (WAIT_FOR_POLL_S too).
#
# Exit 0 = the wait ended because the fact holds (checks settled, the pid
# is gone, or the reply landed); 1 = the budget ran out with the fact not yet true; 2 = bad usage.
# For a wait longer than a session should hold open, park-until.sh instead.
set -uo pipefail
what="${1:-}"; shift || true
timeout_s=1800
# The poll interval; a suite sets it to 0 to walk the loop without the wait.
poll="${WAIT_FOR_POLL_S:-30}"; case "$poll" in ''|*[!0-9]*) poll=30 ;; esac
step="$poll"; [ "$step" -gt 0 ] || step=1
case "$what" in
  checks)
    repo="${1:-}"; num="${2:-}"; shift 2 || { echo "usage: wait-for.sh checks <owner/repo> <pr> [--timeout <s>]" >&2; exit 2; }
    [ "${1:-}" != --timeout ] || { timeout_s="${2:-1800}"; shift 2 || true; }
    { [ -n "$repo" ] && [ -n "$num" ]; } || { echo "usage: wait-for.sh checks <owner/repo> <pr> [--timeout <s>]" >&2; exit 2; }
    waited=0; empty_seen=0
    while [ "$waited" -lt "$timeout_s" ]; do
      # `pending total`: a run not yet concluded — queued, in progress,
      # pending, waiting, REQUESTED, EXPECTED — is pending; and an EMPTY
      # rollup is "settled" only when it is still empty a minute later, since
      # the first poll after a push can land before any run is reported.
      read -r pending total <<<"$(gh pr view "$num" -R "$repo" --json statusCheckRollup \
        --jq '([.statusCheckRollup[]? | select((.conclusion // "") == "" and ((.status // "") == "QUEUED" or (.status // "") == "IN_PROGRESS" or (.status // "") == "PENDING" or (.status // "") == "WAITING" or (.status // "") == "REQUESTED" or (.status // "") == "EXPECTED" or (.state // "") == "PENDING" or (.state // "") == "EXPECTED"))] | length | tostring) + " " + ([.statusCheckRollup[]?] | length | tostring)' 2>/dev/null)"
      case "$pending" in
        0)
          if [ "${total:-0}" -gt 0 ]; then echo "checks settled on $repo#$num"; exit 0; fi
          if [ "$empty_seen" -eq 1 ]; then echo "no checks reported on $repo#$num (none configured, or none reached this head)"; exit 0; fi
          empty_seen=1 ;;
        ''|*[!0-9]*) : ;;
        *) empty_seen=0 ;;
      esac
      sleep "$poll"; waited=$((waited + step))
    done
    echo "checks on $repo#$num still pending after ${timeout_s}s" >&2; exit 1 ;;
  pid)
    pid="${1:-}"; shift || true
    [ "${1:-}" != --timeout ] || { timeout_s="${2:-1800}"; shift 2 || true; }
    case "$pid" in ''|*[!0-9]*) echo "usage: wait-for.sh pid <pid> [--timeout <s>]" >&2; exit 2 ;; esac
    waited=0
    while [ "$waited" -lt "$timeout_s" ]; do
      kill -0 "$pid" 2>/dev/null || { echo "pid $pid is gone"; exit 0; }
      sleep "$poll"; waited=$((waited + step))
    done
    echo "pid $pid still alive after ${timeout_s}s" >&2; exit 1 ;;
  reply)
    id="${1:-}"; shift || true
    timeout_s=300
    if [ "${1:-}" = --timeout ]; then timeout_s="${2:-}"; shift 2 || true; fi
    # An id is a crew-post.sh id: it starts with a letter or digit and holds
    # letters, digits, '.', '_' and '-' only, so it names one file in
    # inbox/new and nothing else. The budget is a positive whole number.
    case "$id" in [A-Za-z0-9]*) ;; *) echo "usage: wait-for.sh reply <message-id> [--timeout <s>]" >&2; exit 2 ;; esac
    case "$id" in *[!A-Za-z0-9._-]*) echo "usage: wait-for.sh reply <message-id> [--timeout <s>]" >&2; exit 2 ;; esac
    case "$timeout_s" in ''|*[!0-9]*|0*) echo "wait-for.sh: --timeout wants a positive number of seconds ('$timeout_s')" >&2; exit 2 ;; esac
    poll="${WAIT_FOR_POLL_S:-5}"; case "$poll" in ''|*[!0-9]*) poll=5 ;; esac
    step="$poll"; [ "$step" -gt 0 ] || step=1
    reply="${DUTY_DIR:-$HOME/duty}/inbox/new/$id.reply"
    waited=0
    while [ "$waited" -lt "$timeout_s" ]; do
      if [ -s "$reply" ]; then cat -- "$reply"; echo; exit 0; fi
      sleep "$poll"; waited=$((waited + step))
    done
    echo "no reply to $id after ${timeout_s}s" >&2; exit 1 ;;
  *) echo "usage: wait-for.sh checks <owner/repo> <pr> [--timeout <s>] | pid <pid> [--timeout <s>] | reply <message-id> [--timeout <s>]" >&2; exit 2 ;;
esac
