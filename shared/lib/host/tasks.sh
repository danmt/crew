# shared/lib/host/tasks.sh — the operator's orders on a member's TASK, not on
# the member (#1013): park, unpark and cancel one claim while the member stays
# on duty.
#
# A claim is what it has always been — on the board, an open issue labelled
# LABEL_CLAIMED and assigned to the member's login (claim-issue.sh). These
# orders add nothing to that shape; what they add is kept on the host, beside
# the member's intent (intent.sh), one directory per fleet:
#
#   <config>/store/tasks/<box>.parked   `<repo>#<n> <ts> <actor> [pr=<n,…>]`
#                                       per line: the claims set aside. Still
#                                       claimed and assigned, so no other
#                                       member takes one; never resumed, never
#                                       counted in the build slot, never
#                                       stalled. pr= names its pull requests,
#                                       whose wakes the host tick drops.
#   <config>/store/tasks/<box>.next     `<repo>#<n> <ts> <actor>`: unparked,
#                                       the member's next work.
#   <config>/store/tasks/<box>.order    `<verb> <repo>#<n> <ts> <actor>
#                                       <deadline-epoch>`: a park or cancel
#                                       under way — the session it is in ends
#                                       at its next safe point (the end of the
#                                       run, as a graceful stop's does), or at
#                                       the deadline by a hard stop; then the
#                                       box finishes it (task-order.sh).
#   <config>/store/tasks/<box>.cancelled `<repo>#<n> <epoch> [pr=<n>[,<n>…]]`:
#                                       the claims the operator cancelled on
#                                       this member — it does not take one
#                                       again for TASK_CANCEL_AVOID_DAYS, and
#                                       never resumes the draft it left; for
#                                       that long its PRs wake nothing.
#   <config>/store/tasks/<box>.fails    the count of failed attempts to finish
#                                       the order under way; at
#                                       TASK_ORDER_MAX_FAILS it is in Needs
#                                       you and the member works on meanwhile.
#   <config>/store/tasks/<box>.unstaged the orders could not be staged (its one
#                                       line: the failed ticks so far): the
#                                       member's crontab stays paused, and the
#                                       tick wakes it for nothing, until they
#                                       are (a box that cannot read them would
#                                       resume a parked claim); past
#                                       TASK_ORDER_MAX_FAILS ticks the idle box
#                                       is stopped and it is in Needs you.
#
# The box reads all of it, with the no-new-claims hold, as ONE staged file,
# `~/duty/task-orders.txt` (task_orders_text): the host writes it whole on
# every change and at every staging, and the engine only reads it
# (shared/lib/duty-tasks.sh). A claim whose order is under way is staged as
# parked, so no session is started on it while the order waits.
#
# The board half — the `set-aside` label where the repository has one, the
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

# task_parked_prs BOX REF — the pull request numbers recorded for a parked REF.
task_parked_prs() {
  _task_list "$1" parked | awk -v r="$2" '$1 == r { for (i = 4; i <= NF; i++) if ($i ~ /^pr=/) { v = substr($i, 4); gsub(",", " ", v); print v } }'
}

# task_parked_set_prs BOX REF PRS — the park's pull requests (space-separated)
# on REF's line, for the tick's wake filter.
task_parked_set_prs() {
  local box="$1" ref="$2" prs="${3// /,}" dir tmp
  dir="$(task_dir)"
  [ -e "$dir/$box.parked" ] || return 0
  tmp="$(mktemp "$dir/.task.XXXXXX")" || return 1
  if _task_list "$box" parked | awk -v r="$ref" -v p="$prs" '
       NF && $1 == r { line = $1 " " $2 " " $3; if (p != "") line = line " pr=" p; print line; next }
       NF { print }' >"$tmp" && mv -f "$tmp" "$dir/$box.parked"; then
    return 0
  fi
  rm -f "$tmp"; return 1
}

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

task_order_clear() { rm -f "$(task_dir)/$1.order" "$(task_dir)/$1.fails"; }

# task_order_fails BOX — the failed attempts to finish the order under way.
task_order_fails() {
  local n
  n="$(head -1 "$(task_dir)/$1.fails" 2>/dev/null)"
  case "$n" in ''|*[!0-9]*) n=0 ;; esac
  printf '%s\n' "$n"
}
# task_order_failed BOX — one more; prints the new count.
task_order_failed() {
  local n
  n=$(( $(task_order_fails "$1") + 1 ))
  printf '%s\n' "$n" >"$(task_dir)/$1.fails" 2>/dev/null || true
  printf '%s\n' "$n"
}
# task_order_max_fails — the failures after which an order is the operator's.
task_order_max_fails() {
  local m="${TASK_ORDER_MAX_FAILS:-3}"
  case "$m" in ''|*[!0-9]*|0) m=3 ;; esac
  printf '%s\n' "$m"
}

# task_avoid_days — how long a cancelled claim is not taken again by the member.
task_avoid_days() {
  local d="${TASK_CANCEL_AVOID_DAYS:-7}"
  case "$d" in ''|*[!0-9]*) d=7 ;; esac
  printf '%s\n' "$d"
}

# task_cancelled_add BOX REF — remembered, with the hour, on the host (and
# staged): the member keeps its own copy too, but a box re-minted from its
# checkpoint must not forget a cancel. The last 200 are kept.
task_cancelled_add() { # BOX REF [PRS] — PRS space- or comma-separated
  local box="$1" ref="$2" prs="${3:-}" dir tmp
  dir="$(task_dir)"; mkdir -p "$dir" || return 1
  tmp="$(mktemp "$dir/.task.XXXXXX")" || return 1
  if { _task_list "$box" cancelled | awk -v r="$ref" 'NF && $1 != r'
       prs="$(printf '%s' "$prs" | tr ' ' ',' | sed 's/^,*//; s/,*$//')"
       printf '%s %s%s\n' "$ref" "$(date +%s)" "${prs:+ pr=$prs}"; } | tail -200 >"$tmp" \
     && mv -f "$tmp" "$dir/$box.cancelled"; then
    return 0
  fi
  rm -f "$tmp"; return 1
}

# task_next_prune BOX DONE — the unparks the box reports dispatched (its
# .unparked-done lines, `<repo>#<n> <ts>`) leave the host's .next: from then
# on the claim is ordinary work, and the record is not staged for ever.
task_next_prune() {
  local box="$1" done_lines="$2" ref ts
  while read -r ref ts _; do
    [ -n "$ref" ] || continue
    if printf '%s\n' "$done_lines" | awk -v r="$ref" -v t="$ts" '$1 == r && $2 == t { f = 1 } END { exit !f }'; then
      task_list_drop "$box" next "$ref" || return 1
    fi
  done < <(_task_list "$box" next)
  return 0
}

# task_unboard_add BOX REF TS ACTOR — an unpark's board half owed (#1013 round
# 3): its comment, then the `set-aside` label off, as the member, in its box.
# Recorded so it is retried until it lands, its failures counted on the line.
task_unboard_add() {
  local box="$1" ref="$2" ts="$3" actor="$4" dir tmp
  dir="$(task_dir)"; mkdir -p "$dir" || return 1
  tmp="$(mktemp "$dir/.task.XXXXXX")" || return 1
  if { _task_list "$box" unboard | awk -v r="$ref" 'NF && $1 != r'
       printf '%s %s %s 0\n' "$ref" "$ts" "$actor"; } >"$tmp" \
     && mv -f "$tmp" "$dir/$box.unboard"; then
    return 0
  fi
  rm -f "$tmp"; return 1
}

# task_unboard_failed BOX REF — one more failure of REF's board half; prints
# the count.
task_unboard_failed() {
  local box="$1" ref="$2" dir tmp n
  dir="$(task_dir)"
  n="$(_task_list "$box" unboard | awk -v r="$ref" '$1 == r { print $4 + 1; exit }')"
  [ -n "$n" ] || n=1
  tmp="$(mktemp "$dir/.task.XXXXXX")" || { printf '%s\n' "$n"; return 0; }
  if _task_list "$box" unboard | awk -v r="$ref" -v n="$n" 'NF { if ($1 == r) $4 = n; print }' >"$tmp"; then
    mv -f "$tmp" "$dir/$box.unboard" || rm -f "$tmp"
  else
    rm -f "$tmp"
  fi
  printf '%s\n' "$n"
}

# task_unboard_due BOX — the first unpark whose board half is still owed and
# has not failed TASK_ORDER_MAX_FAILS times (#1013 r5): a stopped member is
# started for it (`unpark#<ref>`), as for an order — an unpark recorded while
# the fleet's gate held every start is taken up once it lifts.
task_unboard_due() {
  _task_list "$1" unboard | awk -v m="$(task_order_max_fails)" 'NF && ($4 + 0) < m { print $1; exit }'
}

# task_forget BOX — every task record of BOX, and its hold: an unhire hands
# its claims back and a removal forgets the member.
task_forget() {
  rm -f "$(task_dir)/$1".parked "$(task_dir)/$1".next "$(task_dir)/$1".order "$(task_dir)/$1".fails \
    "$(task_dir)/$1".cancelled "$(task_dir)/$1".unstaged "$(task_dir)/$1".checked "$(task_dir)/$1".unboard
  claims_hold_clear "$1"
  # Its review sleep's record (#1061, wake.sh) goes with it.
  ! declare -F wake_review_forget >/dev/null || wake_review_forget "$1"
}

# task_has_orders BOX — rc 0 when the host holds anything the box must read.
task_has_orders() {
  local f
  for f in parked next order cancelled unboard; do [ ! -s "$(task_dir)/$1.$f" ] || return 0; done
  [ -z "$(claims_hold_of "$1")" ] || return 0
  return 1
}

# task_note BOX — the member's task orders in one line for crew status and the
# floor, or nothing: the hold, its parked claims, the order under way.
task_note() {
  local box="$1" parts="" parked fails
  [ -z "$(claims_hold_of "$box")" ] || parts="$(claims_hold_note "$box")"
  if task_order_get "$box"; then
    fails="$(task_order_fails "$box")"
    parts="${parts:+$parts · }$(case "$ORDER_VERB" in park) echo parking ;; *) echo cancelling ;; esac) $ORDER_REF since $ORDER_TS$([ "$fails" -eq 0 ] || echo " — $fails failed attempt(s); crew $ORDER_VERB $box --abort withdraws it")"
  fi
  parked="$(task_list_refs "$box" parked | grep -vxF -- "${ORDER_REF:-}" | paste -sd' ' -)"
  [ -z "$parked" ] || parts="${parts:+$parts · }parked: $parked"
  [ ! -e "$(task_dir)/$box.unstaged" ] || parts="${parts:+$parts · }its task orders are NOT staged — held until they are"
  printf '%s' "$parts"
}

# task_wake_filter BOX — stdin the tick's wake reasons; out the ones that are
# the member's work: a parked claim's pull requests wake nothing (its rounds,
# its waits, a review of it), a ready issue wakes nothing under the
# no-new-claims hold, nor one the operator cancelled on this member lately.
task_wake_filter() {
  local box="$1" prs="" ref p cut cx="" hold=0
  while read -r ref; do
    [ -n "$ref" ] || continue
    for p in $(task_parked_prs "$box" "$ref"); do prs="$prs ${ref%#*}#$p"; done
  done < <(task_list_refs "$box" parked)
  [ -z "$(claims_hold_of "$box")" ] || hold=1
  cut=$(( $(date +%s) - $(task_avoid_days) * 86400 ))
  cx="$(_task_list "$box" cancelled | awk -v c="$cut" 'NF && $2 + 0 >= c { print $1 }' | paste -sd' ' -)"
  # A cancelled claim's PRs, while the member may not take it again: it never
  # resumes that draft, so its activity is not the member's work either.
  prs="$prs $(_task_list "$box" cancelled | awk -v c="$cut" 'NF && $2 + 0 >= c {
      r = $1; sub(/#.*/, "", r)
      for (i = 3; i <= NF; i++) if ($i ~ /^pr=/) { n = split(substr($i, 4), a, ","); for (j = 1; j <= n; j++) if (a[j] != "") printf "%s#%s ", r, a[j] } }')"
  awk -v prs=" $prs " -v cx=" $cx " -v hold="$hold" '
    NF == 0 { next }
    {
      r = $1; kind = r; sub(/#.*/, "", kind); item = substr(r, length(kind) + 2)
      if ((kind == "pr" || kind == "wait" || kind == "review" || kind == "closed" || kind == "comment") && index(prs, " " item " ")) next
      if (kind == "ready" && (hold == 1 || index(cx, " " item " "))) next
      print
    }'
}

# task_orders_text BOX — the box's task-orders.txt, whole:
#   parked <repo>#<n>              set aside (a pending order's claim too)
#   next <repo>#<n> <ts>           unparked: its next work, once per <ts>
#   cancelled <repo>#<n> <epoch>   cancelled on this member: not taken again
#                                  for TASK_CANCEL_AVOID_DAYS, its draft never
#                                  resumed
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
  while read -r ref ts _; do
    if [ -n "$ref" ]; then printf 'cancelled %s %s\n' "$ref" "$ts"; fi
  done < <(_task_list "$box" cancelled)
  [ -z "$(claims_hold_of "$box")" ] || printf 'hold no-new-claims\n'
  printf 'avoid-days %s\n' "$(task_avoid_days)"
}
