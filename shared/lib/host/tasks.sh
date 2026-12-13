# shared/lib/host/tasks.sh — the operator's orders on a member's TASK, not on
# the member (#1013): park, unpark and cancel one claim while the member stays
# on duty.
#
# A claim is what it has always been — on the board, an open issue labelled
# LABEL_CLAIMED and assigned to the member's login (claim-issue.sh). These
# orders add nothing to that shape; what they add is kept on the host, beside
# the member's intent (intent.sh), one directory per fleet:
#
#   <config>/store/tasks/<box>.parked   `<repo>#<n> <ts> <actor>` per line: the
#                                       claims set aside. Still claimed and
#                                       assigned, so no other member takes
#                                       one; never resumed, never counted in
#                                       the build slot, never stalled.
#   <config>/store/tasks/<box>.next     `<repo>#<n> <ts> <actor>`: unparked,
#                                       the member's next work.
#   <config>/store/tasks/<box>.order    `<verb> <repo>#<n> <ts> <actor>
#                                       <deadline-epoch>`: a park or cancel
#                                       under way — the session it is in ends
#                                       at its next safe point (the end of the
#                                       run, as a graceful stop's does), or at
#                                       the deadline by a hard stop; then the
#                                       box finishes it (task-order.sh).
#
# The box reads all of it, with the no-new-claims hold, as ONE staged file,
# `~/duty/task-orders.txt` (task_orders_text): the host writes it whole on
# every change and at every staging, and the engine only reads it
# (shared/lib/duty-tasks.sh). A claim whose order is under way is staged as
# parked, so no session is started on it while the order waits.
#
# The board half — the `parked` label where the repository has one, the
# comments, the draft, the hand-back — is the member's own act, run in the box
# as its login (shared/bin/task-order.sh), like an unhire's release.
#
# shellcheck shell=bash

task_dir() { printf '%s/store/tasks' "$CONFIG_DIR"; }

# task_ref_valid REF — `owner/repo#N`, the only shape an order names.
task_ref_valid() {
  [[ "$1" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9_.-]+#[0-9]+$ ]]
}

_task_actor() {
  local a="${CREW_ACTOR:-${SUDO_USER:-${USER:-$(id -un 2>/dev/null || echo '?')}}}"
  a="${a// /_}"
  printf '%s' "${a//[^A-Za-z0-9_.:@-]/_}"
}

# _task_list_file BOX KIND — the file, or nothing when absent.
_task_list() { cat "$(task_dir)/$1.$2" 2>/dev/null || true; }

# task_list_has BOX KIND REF
task_list_has() { _task_list "$1" "$2" | awk -v r="$3" '$1 == r { f = 1 } END { exit !f }'; }

# task_list_refs BOX KIND — the refs, one per line, in the order written.
task_list_refs() { _task_list "$1" "$2" | awk 'NF { print $1 }'; }

# task_list_add BOX KIND REF — written atomically; adding a ref twice is one.
task_list_add() {
  local box="$1" kind="$2" ref="$3" dir tmp
  dir="$(task_dir)"; mkdir -p "$dir" || return 1
  tmp="$(mktemp "$dir/.task.XXXXXX")" || return 1
  if { _task_list "$box" "$kind" | awk -v r="$ref" 'NF && $1 != r'
       printf '%s %s %s\n' "$ref" "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$(_task_actor)"; } >"$tmp" \
     && mv -f "$tmp" "$dir/$box.$kind"; then
    return 0
  fi
  rm -f "$tmp"; return 1
}

# task_list_drop BOX KIND REF — the ref goes; an emptied list goes with it.
task_list_drop() {
  local box="$1" kind="$2" ref="$3" dir tmp
  dir="$(task_dir)"
  [ -e "$dir/$box.$kind" ] || return 0
  tmp="$(mktemp "$dir/.task.XXXXXX")" || return 1
  if _task_list "$box" "$kind" | awk -v r="$ref" 'NF && $1 != r' >"$tmp" && mv -f "$tmp" "$dir/$box.$kind"; then
    [ -s "$dir/$box.$kind" ] || rm -f "$dir/$box.$kind"
    return 0
  fi
  rm -f "$tmp"; return 1
}

# task_order_get BOX — sets ORDER_VERB ORDER_REF ORDER_TS ORDER_ACTOR
# ORDER_DEADLINE; rc 1 when no order is under way. A line that does not parse
# is no order (and is said by the caller that finds the file).
# shellcheck disable=SC2034  # the ORDER_* globals are the callers' (cli/crew)
task_order_get() {
  local f
  f="$(task_dir)/$1.order"
  ORDER_VERB=""; ORDER_REF=""; ORDER_TS=""; ORDER_ACTOR=""; ORDER_DEADLINE=""
  [ -r "$f" ] || return 1
  read -r ORDER_VERB ORDER_REF ORDER_TS ORDER_ACTOR ORDER_DEADLINE _ <"$f" || return 1
  case "$ORDER_VERB" in park|cancel) ;; *) return 1 ;; esac
  task_ref_valid "$ORDER_REF" || return 1
  case "$ORDER_DEADLINE" in ''|*[!0-9]*) ORDER_DEADLINE=0 ;; esac
  return 0
}

# task_order_set BOX VERB REF DEADLINE_EPOCH
task_order_set() {
  local dir tmp
  dir="$(task_dir)"; mkdir -p "$dir" || return 1
  tmp="$(mktemp "$dir/.task.XXXXXX")" || return 1
  if printf '%s %s %s %s %s\n' "$2" "$3" "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$(_task_actor)" "$4" >"$tmp" \
     && mv -f "$tmp" "$dir/$1.order"; then
    return 0
  fi
  rm -f "$tmp"; return 1
}

task_order_clear() { rm -f "$(task_dir)/$1.order"; }

# task_orders_text BOX — the box's task-orders.txt, whole:
#   parked <repo>#<n>              set aside (a pending order's claim too)
#   next <repo>#<n> <ts>           unparked: its next work, once per <ts>
#   hold no-new-claims             claim nothing new
task_orders_text() {
  local box="$1" ref ts
  printf '# crew task orders (#1013) — staged by the host on every change; the engine only reads this\n'
  task_list_refs "$box" parked | awk 'NF { print "parked", $1 }'
  if task_order_get "$box" && ! task_list_has "$box" parked "$ORDER_REF"; then
    printf 'parked %s\n' "$ORDER_REF"
  fi
  while read -r ref ts _; do
    if [ -n "$ref" ]; then printf 'next %s %s\n' "$ref" "$ts"; fi
  done < <(_task_list "$box" next)
  [ -z "$(claims_hold_of "$box")" ] || printf 'hold no-new-claims\n'
}
