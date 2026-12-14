#!/usr/bin/env bash
# task-order.sh — carry out the operator's order on ONE claim, as this member
# (#1013). Run by the host over box exec (cli/crew: crew park, unpark, cancel,
# and the host tick that finishes them), never by a session.
#
#   task-order.sh claims                              stdin: the repositories
#   task-order.sh park   <owner/repo> <n> <actor> <box>
#   task-order.sh cancel <owner/repo> <n> <actor> <box>
#   task-order.sh unpark <owner/repo> <n> <actor> <box>
#   task-order.sh stop-run                            the hard stop
#   task-order.sh version                             `task-order <protocol>`
#
# `version` is how the host knows this engine carries the orders at all (an
# older one has no task-order.sh): asked explicitly, never inferred from an
# exit code.
# park and cancel run UNDER THE DUTY LOCK, taken as duty.sh takes it (`flock
# -n` on $DUTY_DIR/.duty.lock): the host asks only once its probe read the box
# idle, so a lock held here means a run started in between, and the answer is
# 199 — the host tick asks again — never a wait, and never a board write under
# a running session (#766's rule: one writer per member at a time). The work
# they read is in shared/lib/duty-tasks.sh.
#
# Exit 0 done · 1 failed (said; retried) · 2 usage · 3 the claim is gone (closed,
# or no longer this member's: said as `gone <repo>#<n>: <why>`; the host
# clears the order) · 199 a duty run holds the lock.
set -uo pipefail

DUTY_DIR="${DUTY_DIR:-$HOME/duty}"
verb="${1:-}"

# The protocol the host speaks to this script; bumped when a verb's meaning
# or an exit code changes.
TASK_ORDER_PROTOCOL=1

usage() { echo "usage: task-order.sh claims | park|cancel|unpark <owner/repo> <n> <actor> <box> | stop-run | version" >&2; exit 2; }

case "$verb" in
  version) [ "$#" -eq 1 ] || usage; echo "task-order $TASK_ORDER_PROTOCOL"; exit 0 ;;
  claims|stop-run) [ "$#" -eq 1 ] || usage ;;
  park|cancel|unpark)
    [ "$#" -eq 5 ] || { [ "$verb" = unpark ] && [ "$#" -eq 6 ]; } || usage
    [[ "$2" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9_.-]+$ ]] || usage
    [[ "$3" =~ ^[0-9]+$ ]] || usage ;;
  *) usage ;;
esac

if [ "$verb" = park ] || [ "$verb" = cancel ]; then
  if [ -z "${TASK_ORDER_LOCKED:-}" ]; then
    rc=0
    env TASK_ORDER_LOCKED=1 DUTY_DIR="$DUTY_DIR" flock -n -E 199 "$DUTY_DIR/.duty.lock" "$0" "$@" || rc=$?
    if [ "$rc" -eq 199 ]; then
      echo "task-order.sh: a duty run holds $DUTY_DIR/.duty.lock — nothing done" >&2
    fi
    exit "$rc"
  fi
fi

# shellcheck source=../lib/common.sh disable=SC1091
source "$DUTY_DIR/lib/common.sh"
load_conf
# shellcheck source=../lib/duty-tasks.sh disable=SC1091
source "$DUTY_DIR/lib/duty-tasks.sh"

if [ "$verb" = stop-run ]; then
  task_order_stop_run
  exit $?
fi

ME="$(gh_identity)"
[ -n "$ME" ] || { echo "task-order.sh: this box has no working GitHub login — nothing done"; exit 1; }

case "$verb" in
  claims) task_order_claims; exit $? ;;
  unpark) task_order_unpark "$2" "$3" "$4" "$5" "${6:-}"; exit $? ;;
esac

mkdir -p "$WORK_DIR" "$TREES_DIR" "$LOG_DIR"
# The worktree save and the handoff note are the builder's own (#993, #760).
# shellcheck source=../lib/duty-review.sh disable=SC1091
source "$DUTY_DIR/lib/duty-review.sh"
# shellcheck source=../lib/duty-builder.sh disable=SC1091
source "$DUTY_DIR/lib/duty-builder.sh"
log "task order: $verb $2#$3 by $4"
"task_order_$verb" "$2" "$3" "$4" "$5"
