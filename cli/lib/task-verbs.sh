# cli/lib/task-verbs.sh — a member's task: park, unpark, cancel and finish.
# Sourced by cli/crew; no module runs on its own (#1058).
# shellcheck shell=bash


# --- a member's task: park / unpark / cancel, and finish (#1013) ---------------
# The lifecycle verbs above act on the whole MEMBER. These act on ONE CLAIM and
# leave the member on duty (shared/lib/host/tasks.sh keeps the orders):
#
#   park    the current claim is set aside: the run it is in ends at its next
#           safe point — the end of the run, as a graceful stop's does, or a
#           hard stop at TASK_ORDER_GRACE_S (--force: now) — its work is saved
#           to a wip/ ref through the secrets gate, its PR goes back to draft,
#           and it stays claimed and reserved to this member. The member takes
#           other work on its next tick; any number of claims may be parked.
#   unpark  a parked claim becomes the member's next work.
#   cancel  the current claim (or a parked one, named) is handed back: the run
#           ends the same way, the work is saved, the handoff note goes on the
#           issue, the PR is left a draft for whoever continues it, and the issue goes
#           back to ready. The member stays on duty.
#   finish  no new claims: the box stays up, the current task finishes, and
#           nothing new is claimed. `crew start` lifts it, as it lifts a stop.
#
# While a park or cancel is under way the member's crontab is paused (as a
# graceful stop pauses it) and the host tick wakes it for nothing else; the
# tick finishes the order once the run has ended, or ends the run at the
# deadline. The board half is the member's own act, in its box, under its duty
# lock (shared/bin/task-order.sh).

# task_stage BOX — the box's task-orders.txt, whole, as the host holds it now.
# A staging that fails while the host holds orders FAILS CLOSED: it is
# recorded (<box>.unstaged), and until a later staging lands the tick keeps
# the member's crontab paused and wakes it for nothing — a box that cannot
# read its orders would resume a parked claim, or claim under a hold.
task_stage() {
  local f rc=0 flag
  flag="$(task_dir)/$1.unstaged"
  task_conf   # the settings it stages (avoid-days), as the host has them
  f="$(mktemp)" || return 1
  task_orders_text "$1" >"$f"
  bxput "$1" "$f" 'duty/task-orders.txt' >/dev/null 2>&1 || rc=1
  rm -f "$f"
  if [ "$rc" -eq 0 ]; then
    rm -f "$flag"
  elif task_has_orders "$1"; then
    task_unstaged_mark "$1"
  fi
  return "$rc"
}

# task_unstaged_mark BOX — its box does not hold the orders the host does:
# every start stages them before its crontab is live (task_cron_arm), and the
# tick re-stages a running one. Its count of tries is kept when already set.
task_unstaged_mark() {
  local flag
  flag="$(task_dir)/$1.unstaged"
  [ -e "$flag" ] || { mkdir -p "$(task_dir)" && echo 0 >"$flag"; }
}

# task_unstaged_ticks BOX — the ticks its orders have failed to stage on (0).
task_unstaged_ticks() {
  local n
  n="$(head -1 "$(task_dir)/$1.unstaged" 2>/dev/null)"
  case "$n" in ''|*[!0-9]*) n=0 ;; esac
  printf '%s\n' "$n"
}

# task_order_holds BOX — rc 0 while an order under way holds the member: its
# crontab paused, a hard stop at the deadline, no session beside it. One that
# has failed TASK_ORDER_MAX_FAILS times holds it no longer (Needs you): it is
# tried only when the member is idle, and never ends a run.
task_order_holds() {
  task_order_get "$1" && [ "$(task_order_fails "$1")" -lt "$(task_order_max_fails)" ]
}

# task_cron_arm BOX — the member's crontab after a start (#1013): its task
# orders are staged FIRST, then the crontab is resumed — unless an order holds
# it, or the orders could not be staged while the host holds some (fail
# closed: a box that cannot read them would resume a parked claim, or claim
# under a hold). rc 1 in that last case, said.
#
# THE ONE CRONTAB RESUME: every path that makes a member's crontab live comes
# here (a start, an admission, a reset, `crew resume`, an order's end); the
# raw resume (_host_resume_raw_sh) has no other caller, and a test reds one.
# rc 0 armed, or held by an order (said) · 1 held, the orders unstaged (said)
# · 3 the crontab did not take the resume.
task_cron_arm() {
  local b="$1"
  task_conf
  if ! task_stage "$b"; then
    if task_has_orders "$b"; then
      bxn "$b" "$(host_pause_sh)" >/dev/null 2>&1 || true
      echo "  $b: its task orders could NOT be staged — held (crontab paused, no wake) until they are"
      return 1
    fi
    # Nothing to stage that it could misread: no hold to keep.
    rm -f "$(task_dir)/$b.unstaged"
  fi
  if task_order_holds "$b"; then
    bxn "$b" "$(host_pause_sh)" >/dev/null 2>&1 || true
    echo "  $b: its crontab stays paused — the $ORDER_VERB of $ORDER_REF is under way; the host tick finishes it ('crew $ORDER_VERB $b --abort' withdraws it)"
    return 0
  fi
  # A re-stage it owes (#1014) keeps it paused too (#1013 r6): an order's end
  # or withdrawal must not make live a crontab the fleet's repository move
  # commented — its cron would run on the old staging. The re-stage (the
  # tick's lift, or the gate at its next start) makes it live once made.
  if restage_owed "$b"; then
    bxn "$b" "$(host_pause_sh)" >/dev/null 2>&1 || true
    echo "  $b: its crontab stays paused — it owes a re-stage with its fleet's repository; made live once that is done"
    return 0
  fi
  # TASK_CRON_SAY=1 (crew resume): the box's own answer is said, as it was
  # before the resume went through here ("resumed N", "nothing to resume", or
  # why it failed).
  local out rc=0
  out="$(bxn "$b" "$(_host_resume_raw_sh)" 2>&1)" || rc=$?
  [ -z "${TASK_CRON_SAY:-}" ] || [ -z "$out" ] || printf '%s\n' "$out"
  [ "$rc" -eq 0 ] || return 3
  return 0
}

# task_engine_ok BOX — rc 0 when the member's engine carries the orders: its
# task-order.sh answers `version` with the protocol this host speaks. Asked
# explicitly; an exit code is never read as "an older engine".
task_engine_ok() {
  local v
  # shellcheck disable=SC2016  # HOME expands inside the box
  v="$(bxn "$1" 'if [ -x "$HOME/duty/bin/task-order.sh" ]; then "$HOME/duty/bin/task-order.sh" version; else echo absent; fi' 2>/dev/null | tr -d '\r' | tail -1)"
  [ "$v" = "task-order 1" ]
}

# task_conf — the task settings, as the host's fleet.conf and the defaults say.
task_conf() {
  TASK_CANCEL_AVOID_DAYS="$(tick_conf_value TASK_CANCEL_AVOID_DAYS)"
  TASK_ORDER_MAX_FAILS="$(tick_conf_value TASK_ORDER_MAX_FAILS)"
  export TASK_CANCEL_AVOID_DAYS TASK_ORDER_MAX_FAILS
}

# task_order_drop BOX — the order under way withdrawn: its record, the park
# it was (a park never finished leaves nothing parked), staged, and the
# member's crontab live again.
task_order_drop() {
  local name="$1" verb="$ORDER_VERB" ref="$ORDER_REF"
  task_order_clear "$name"
  [ "$verb" != park ] || task_list_drop "$name" parked "$ref" || true
  task_cron_arm "$name" || true
}

# task_grace_s — how long a park or cancel lets the run it lands in go on.
task_grace_s() {
  local g
  g="$(tick_conf_value TASK_ORDER_GRACE_S)"
  case "$g" in ''|*[!0-9]*) g=900 ;; esac
  printf '%s\n' "$g"
}

# task_fleet_unsettled — prints why this fleet's repository is not settled
# (#1014, fleet_repo_gate); nothing when it is. A verb of #1013 that would
# START a member there does not: the gate holds every start, and its own tick
# (gated too) takes the member up once the fleet is settled (#1013 r4).
task_fleet_unsettled() {
  fleet_repo_problem "$CONFIG_DIR" "$FLEET_CONF" 2>/dev/null || true
}

# task_box_up BOX — the member's box running, starting a sleeping one once (as
# its own wake does): the board half of an order is done as itself, in it.
# Not on a fleet whose repository is not settled: nothing changed, said.
task_box_up() {
  local b="$1" st problem
  st="$(box_state "$b")"
  case "$st" in
    running) return 0 ;;
    stopped)
      problem="$(task_fleet_unsettled)"
      if [ -n "$problem" ]; then
        echo "  $b: asleep, and not started while this fleet's repository is not settled ($problem) — nothing changed"
        return 1
      fi
      echo "  $b: asleep — starting it, to carry the order out as itself"
      member_bring_up "$b" || return 1
      [ "$(box_state "$b")" = running ] || { echo "  $b: it did not start — nothing changed"; return 1; } ;;
    *) echo "  $b: its box is $st — nothing changed"; return 1 ;;
  esac
}

# task_claims BOX — the member's claims on its fleet's boards, `<repo>#<n>` per
# line, read in its box as its login. rc is task-order.sh's.
task_claims() {
  # shellcheck disable=SC2016  # HOME expands inside the box
  bxpipe "$1" '"$HOME"/duty/bin/task-order.sh claims' "$(production_registry)"$'\n' 2>&1 | tr -d '\r'
  return "${PIPESTATUS[0]}"
}

task_verb_ing() { case "$1" in park) echo parking ;; cancel) echo cancelling ;; *) echo "$1" ;; esac; }

# task_order_finish BOX — the order's board half, in the box, as the member;
# then the host's record, the staging and the crontab. rc 0 finished · 2
# deferred (a run took the lock) · 1 failed (the order stands, retried).
task_order_finish() {
  local name="$1" verb="$ORDER_VERB" ref="$ORDER_REF" repo num out rc=0 prs fails max
  repo="${ref%#*}"; num="${ref##*#}"
  out="$(bxn "$name" "\"\$HOME\"/duty/bin/task-order.sh $verb $repo $num $ORDER_ACTOR $name" 2>&1)" || rc=$?
  out="$(printf '%s\n' "$out" | tr -d '\r')"
  printf '%s\n' "$out" | sed '/^[[:space:]]*$/d; s/^[[:space:]]*//' | sed "s/^/  $name: /"
  case "$rc" in
    0) ;;
    199) task_order_attempt_failed "$name" "a run took its lock first"; return 2 ;;
    3)
      # The claim is not the member's any more (closed, or handed on): there is
      # nothing to set aside or hand back. The order goes, said.
      task_order_drop "$name"
      task_list_drop "$name" parked "$ref" || true
      task_list_drop "$name" next "$ref" || true
      task_stage "$name" || true
      echo "  $name: the $verb of $ref is withdrawn — $(printf '%s\n' "$out" | sed -n "s/^gone [^:]*: //p" | head -1)"
      return 0 ;;
    *)
      if ! task_engine_ok "$name"; then
        task_order_drop "$name"
        echo "  $name: its engine does not carry park and cancel — nothing changed; upgrade it first: crew upgrade $name"
        return 1
      fi
      task_order_attempt_failed "$name" "it did not finish"
      return 1 ;;
  esac
  if [ "$verb" = cancel ]; then
    # Its PRs wake nothing while it may not take the issue again: the ones the
    # box named, or those the park had recorded.
    prs="$(printf '%s\n' "$out" | sed -n "s/^cancelled $(printf '%s' "$ref" | sed 's/[.[\*^$/]/\\&/g') .* pr=//p" | head -1)"
    [ -n "$prs" ] || prs="$(task_parked_prs "$name" "$ref" | paste -sd' ' -)"
    task_list_drop "$name" parked "$ref"
  fi
  if [ "$verb" = park ]; then
    prs="$(printf '%s\n' "$out" | sed -n "s/^parked $(printf '%s' "$ref" | sed 's/[.[\*^$/]/\\&/g') pr=//p" | head -1)"
    [ -z "$prs" ] || task_parked_set_prs "$name" "$ref" "$prs" || true
  fi
  [ "$verb" != cancel ] || task_cancelled_add "$name" "$ref" "$prs" || echo "  $name: the cancel of $ref could not be remembered on the host — the box remembers it"
  task_order_clear "$name"
  task_cron_arm "$name" || true
  case "$verb" in
    park) echo "  $name: parked $ref — set aside, still its own; it takes other work on its next tick ('crew unpark $name $ref' makes it its next work)" ;;
    cancel) echo "  $name: cancelled $ref — handed back to the board; it stays on duty and claims something else on its next tick" ;;
  esac
}

# task_order_attempt_failed BOX WHY — one failed attempt at the order under way
# (its board half, the hard stop, the probe that would say the run ended, or a
# run that took the lock first), COUNTED: at TASK_ORDER_MAX_FAILS it is the
# operator's (Needs you) and no longer holds the member — its crontab is live
# again, through the one crontab resume — while the tick keeps trying.
task_order_attempt_failed() {
  local name="$1" why="$2" verb="$ORDER_VERB" ref="$ORDER_REF" fails max
  fails="$(task_order_failed "$name")"; max="$(task_order_max_fails)"
  if [ "$fails" -ge "$max" ]; then
    task_cron_arm "$name" >/dev/null || true
    echo "  $name: the $verb of $ref failed $fails times ($why) — it is in Needs you; the member works on meanwhile, the tick keeps trying; 'crew $verb $name --abort' withdraws it"
  else
    echo "  $name: the $verb of $ref: $why ($fails of $max) — the host tick tries again"
  fi
}

# task_order_progress BOX DRY — one step of the order under way, if any: wait
# for the run it landed in to end, end it at the deadline, then finish it.
# rc 0 none or finished · 2 still under way · 1 failed this step.
task_order_progress() {
  local name="$1" dry="$2" st pstate now by="" out
  task_order_get "$name" || return 0
  st="$(box_state "$name")"
  if [ "$st" != running ]; then
    # A sleeping box is started for it as for any work — through the tick's
    # own admission (the order# reason below), under the host's caps.
    echo "  $name: the $ORDER_VERB of $ORDER_REF waits for its box ($st) — the tick starts it for the order (pending until then)"
    return 2
  fi
  read -r pstate _ <<<"$(drain_probe "$name")"
  if [ -z "$pstate" ] || [ "$pstate" = unreadable ]; then
    [ "$dry" -eq 1 ] || task_order_attempt_failed "$name" "its box could not say whether a run holds its lock"
    return 1
  fi
  if [ "$pstate" != idle ] && ! task_order_holds "$name"; then
    # Failed TASK_ORDER_MAX_FAILS times: the member works on, and the order is
    # tried again only between its runs — never by ending one.
    echo "  $name: the $ORDER_VERB of $ORDER_REF (in Needs you) is tried again once the member is idle ($pstate) — no hard stop"
    return 2
  fi
  if [ "$pstate" != idle ]; then
    now="$(date +%s)"
    if [ "$ORDER_DEADLINE" -eq 0 ] || [ "$now" -lt "$ORDER_DEADLINE" ]; then
      [ "$ORDER_DEADLINE" -eq 0 ] || by=", by $(date -u -d "@$ORDER_DEADLINE" '+%Y-%m-%dT%H:%MZ' 2>/dev/null || echo "$ORDER_DEADLINE") at the latest — then the run is ended and its work saved"
      echo "  $name: $(task_verb_ing "$ORDER_VERB") $ORDER_REF — the run it is in ends first ($pstate)$by"
      return 2
    fi
    if [ "$dry" -eq 1 ]; then
      echo "  $name: the $ORDER_VERB of $ORDER_REF is past its deadline — would end the run (a hard stop) and finish it"
      return 2
    fi
    echo "  $name: the $ORDER_VERB of $ORDER_REF is past its deadline — ending the run it is in (a hard stop); its work is saved"
    # shellcheck disable=SC2016  # HOME expands inside the box
    if ! out="$(bxn "$name" '"$HOME"/duty/bin/task-order.sh stop-run' 2>&1)"; then
      task_order_attempt_failed "$name" "the hard stop FAILED: $(printf '%s' "$out" | tr -d '\r' | tail -1)"
      return 1
    fi
  fi
  if [ "$dry" -eq 1 ]; then
    echo "  $name: would finish the $ORDER_VERB of $ORDER_REF"
    return 2
  fi
  task_order_finish "$name"
}

# task_tick_prune BOX — the host's records against the box (#1013), for a
# running member: unparks it has dispatched leave .next (its .unparked-done
# says which); and, at most hourly, a parked claim that is closed or no
# longer the member's leaves the parked list — and Needs you — said, rather
# than offered for an unpark that cannot be.
task_tick_prune() {
  local b="$1" dir changed=0 done_lines stamp now last claims ref
  dir="$(task_dir)"
  if [ -s "$dir/$b.next" ]; then
    done_lines="$(bxn "$b" 'cat ~/duty/.unparked-done 2>/dev/null' 2>/dev/null | tr -d '\r')"
    if [ -n "$done_lines" ]; then
      local before; before="$(task_list_refs "$b" next | paste -sd' ' -)"
      task_next_prune "$b" "$done_lines" || true
      [ "$before" = "$(task_list_refs "$b" next | paste -sd' ' -)" ] || changed=1
    fi
  fi
  if [ -s "$dir/$b.parked" ]; then
    stamp="$dir/$b.checked"; now="$(date +%s)"
    last="$(head -1 "$stamp" 2>/dev/null)"; case "$last" in ''|*[!0-9]*) last=0 ;; esac
    if [ $((now - last)) -ge "${TASK_PARKED_CHECK_S:-3600}" ] && claims="$(task_claims "$b")"; then
      printf '%s\n' "$now" >"$stamp" 2>/dev/null || true
      while read -r ref; do
        [ -n "$ref" ] || continue
        if task_order_get "$b" && [ "$ref" = "$ORDER_REF" ]; then continue; fi
        grep -qxF -- "$ref" <<<"$claims" && continue
        task_list_drop "$b" parked "$ref" || continue
        task_list_drop "$b" next "$ref" || true
        changed=1
        echo "  $b: $ref is no longer its claim (closed, or handed on) — dropped from its parked list"
      done < <(task_list_refs "$b" parked)
    fi
  fi
  [ "$changed" -eq 0 ] || task_stage "$b" || echo "  $b: its task orders could not be staged — held until they are"
  return 0
}

# task_order_cmd VERB ARGS — crew park | crew cancel.
task_order_cmd() {
  local verb="$1" b="" ref="" force=0 abort=0 claims rc=0 cands parked active n deadline
  shift
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --force) force=1; shift ;;
      --abort) abort=1; shift ;;
      -*) usage_error "unknown argument '$1' (usage: $(synopsis_of "$verb"))" ;;
      *)
        if [ -z "$b" ]; then b="$1"; elif [ -z "$ref" ]; then ref="$1"; else usage_error "usage: $(synopsis_of "$verb")"; fi
        shift ;;
    esac
  done
  member_guard "$verb" "$b"
  [ -z "$ref" ] || task_ref_valid "$ref" || usage_error "'$ref' is not <owner/repo>#<n> (usage: $(synopsis_of "$verb"))"
  if [ "$abort" -eq 1 ]; then
    # --abort on the verb that started it: no new verb to learn, and a
    # `crew park --abort` never withdraws a cancel by mistake.
    [ "$force" -eq 0 ] || usage_error "--abort and --force are each other's opposite (usage: $(synopsis_of "$verb"))"
    task_order_get "$b" || { echo "  $b: no $verb is under way — nothing to withdraw"; return 0; }
    [ "$ORDER_VERB" = "$verb" ] || die "$b: the order under way is a $ORDER_VERB of $ORDER_REF — 'crew $ORDER_VERB $b --abort' withdraws it"
    [ -z "$ref" ] || [ "$ref" = "$ORDER_REF" ] || die "$b: the $verb under way is of $ORDER_REF, not $ref"
    ref="$ORDER_REF"
    task_order_drop "$b"
    case "$verb" in
      park) echo "  $b: the park of $ref is withdrawn — it is not parked; a \`set-aside\` label or comment already on the board stays" ;;
      *) echo "  $b: the cancel of $ref is withdrawn — the claim stays as the board has it now" ;;
    esac
    return 0
  fi
  case "$(intent_of "$b")" in
    on-duty) ;;
    off-duty) die "$b is off duty — it holds no claims ('crew hire $b' puts it back on duty)" ;;
    *) die "$b is $(intent_of "$b") by the operator — a $verb sets one task aside for a member on duty; 'crew start $b' first" ;;
  esac
  if task_order_get "$b"; then
    die "$b: a $ORDER_VERB of $ORDER_REF is already under way (since $ORDER_TS) — the host tick finishes it"
  fi
  task_box_up "$b" || return 1
  task_engine_ok "$b" || die "$b's engine does not carry park and cancel — upgrade it first: crew upgrade $b"
  claims="$(task_claims "$b")" || rc=$?
  [ "$rc" -eq 0 ] || die "$b's claims could not be read — nothing changed: $(printf '%s\n' "$claims" | tail -1)"
  cands="$(printf '%s\n' "$claims" | grep -E '^[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9_.-]+#[0-9]+$' || true)"
  parked="$(task_list_refs "$b" parked)"
  if [ -n "$ref" ]; then
    grep -qxF -- "$ref" <<<"$cands" \
      || die "$ref is not $b's claim — its claims: $(printf '%s\n' "$cands" | paste -sd' ' - | sed 's/^$/none/')"
    if [ "$verb" = park ] && grep -qxF -- "$ref" <<<"$parked"; then
      echo "  $b: $ref is parked already — 'crew unpark $b $ref' makes it its next work"
      return 0
    fi
  else
    # The current claim: the one not parked. One active claim is the rule; a
    # member holding more is asked which, never guessed for.
    active="$(grep -vxF -f <(printf '%s\n' "$parked" | sed '/^$/d') <<<"$cands" || true)"
    [ -n "$parked" ] || active="$cands"
    n="$(printf '%s\n' "$active" | awk 'NF' | wc -l | tr -d ' ')"
    case "$n" in
      0) die "$b holds no current claim to $verb${parked:+ — its parked claims: $(printf '%s\n' "$parked" | paste -sd' ' -) (name one: crew $verb $b <owner/repo>#<n>)}" ;;
      1) ref="$(printf '%s\n' "$active" | awk 'NF')" ;;
      *) die "$b holds $n claims: $(printf '%s\n' "$active" | paste -sd' ' -) — name the one: crew $verb $b <owner/repo>#<n>" ;;
    esac
  fi
  # A parked claim has no run on it: cancelling one waits for whatever run is
  # in, and never ends that run (its deadline is 0 — no hard stop).
  if [ "$verb" = cancel ] && grep -qxF -- "$ref" <<<"$parked"; then
    deadline=0
  elif [ "$force" -eq 1 ]; then
    deadline="$(date +%s)"
  else
    deadline=$(( $(date +%s) + $(task_grace_s) ))
  fi
  # An unpark of it whose board half is still owed is superseded (#1013 r4):
  # run later, it would strip the `set-aside` this park or cancel relies on.
  task_list_drop "$b" unboard "$ref" || die "could not drop the unpark of $ref still owed — nothing changed"
  task_order_set "$b" "$verb" "$ref" "$deadline" || die "could not write $b's task order"
  if [ "$verb" = park ]; then task_list_add "$b" parked "$ref" || die "could not record $ref as parked"; fi
  task_list_drop "$b" next "$ref" || true
  task_stage "$b" || echo "  $b: its task orders could not be staged now — its next wake stages them"
  bxn "$b" "$(host_pause_sh)" >/dev/null 2>&1 || echo "  $b: its crontab could not be paused — a run of its own may start before the $verb finishes"
  rc=0; task_order_progress "$b" 0 || rc=$?
  [ "$rc" -ne 1 ] || return 1
  return 0
}

cmd_park() { task_order_cmd park "$@"; }
cmd_cancel() { task_order_cmd cancel "$@"; }

# task_unboard_run BOX REF — the owed board half of REF's unpark, in the box as
# the member. rc 0 landed (the record goes) · 3 the claim is gone (the unpark
# goes with it, said) · 1 not yet (counted; at TASK_ORDER_MAX_FAILS it is in
# Needs you, and the tick keeps trying).
task_unboard_run() {
  local b="$1" ref="$2" ts actor out rc=0 n max
  read -r _ ts actor _ <<<"$(_task_list "$b" unboard | awk -v r="$ref" '$1 == r { print; exit }')"
  [ -n "$ts" ] || return 0
  out="$(bxn "$b" "\"\$HOME\"/duty/bin/task-order.sh unpark ${ref%#*} ${ref##*#} ${actor:-operator} $b $ts" 2>&1)" || rc=$?
  out="$(printf '%s\n' "$out" | tr -d '\r')"
  case "$rc" in
    0)
      task_list_drop "$b" unboard "$ref" || true
      printf '%s\n' "$out" | sed '/^[[:space:]]*$/d; s/^[[:space:]]*//' | grep -v '^unparked ' | sed "s/^/  $b: /" || true
      return 0 ;;
    3)
      task_list_drop "$b" unboard "$ref" || true
      task_list_drop "$b" next "$ref" || true
      task_list_drop "$b" parked "$ref" || true
      task_stage "$b" || true
      echo "  $b: the unpark of $ref is withdrawn — $(printf '%s\n' "$out" | sed -n 's/^gone [^:]*: //p' | head -1)"
      return 3 ;;
  esac
  n="$(task_unboard_failed "$b" "$ref")"; max="$(task_order_max_fails)"
  printf '%s\n' "$out" | sed '/^[[:space:]]*$/d; s/^[[:space:]]*//' | sed "s/^/  $b: /" || true
  if [ "$n" -ge "$max" ]; then
    echo "  $b: the board half of the unpark of $ref (its comment, then \`set-aside\` off) failed $n times — it is in Needs you; the unpark stands, tried again on each tick while $b runs and when it next starts (crew start $b)"
  else
    echo "  $b: the board half of the unpark of $ref did not land ($n of $max) — the host tick tries again"
  fi
  return 1
}

cmd_unpark() {
  max_args unpark 2 "$@"
  local b="${1:-}" ref="${2:-}" refs n st out
  member_guard unpark "$b"
  [ -z "$ref" ] || task_ref_valid "$ref" || usage_error "'$ref' is not <owner/repo>#<n> (usage: $(synopsis_of unpark))"
  refs="$(task_list_refs "$b" parked)"
  if task_order_get "$b" && [ "$ORDER_VERB" = park ]; then
    # A park still under way is not parked yet: it finishes first.
    refs="$(grep -vxF -- "$ORDER_REF" <<<"$refs" || true)"
    [ "$ref" != "$ORDER_REF" ] || die "$b: the park of $ref is still under way — unpark it once the host tick has finished it"
  fi
  if [ -n "$ref" ]; then
    grep -qxF -- "$ref" <<<"$refs" || die "$ref is not parked for $b — its parked claims: $(printf '%s\n' "$refs" | awk 'NF' | paste -sd' ' - | sed 's/^$/none/')"
  else
    n="$(printf '%s\n' "$refs" | awk 'NF' | wc -l | tr -d ' ')"
    case "$n" in
      0) die "$b has no parked claim" ;;
      1) ref="$(printf '%s\n' "$refs" | awk 'NF')" ;;
      *) die "$b has $n parked claims: $(printf '%s\n' "$refs" | awk 'NF' | paste -sd' ' -) — name the one: crew unpark $b <owner/repo>#<n>" ;;
    esac
  fi
  # Still its claim? A running box is asked (a stopped one is not started for
  # the question: its next wake's prune answers it).
  if [ "$(box_state "$b")" = running ] && task_engine_ok "$b"; then
    local claims
    if claims="$(task_claims "$b")" && ! grep -qxF -- "$ref" <<<"$claims"; then
      task_list_drop "$b" parked "$ref" || true
      task_stage "$b" || true
      die "$ref is no longer $b's claim (closed, or handed on) — dropped from its parked list; nothing to unpark"
    fi
  fi
  task_list_drop "$b" parked "$ref" || die "could not update $b's parked claims"
  task_list_add "$b" next "$ref" || die "could not record $ref as $b's next work"
  # Its board half (a comment, then `set-aside` off) is owed until it lands:
  # recorded, done now if the box is up, else by the tick — retried, counted.
  task_unboard_add "$b" "$ref" "$(_task_list "$b" next | awk -v r="$ref" '$1 == r { print $2; exit }')" "$(_task_actor)" \
    || echo "  $b: its board half could not be recorded — 'crew unpark $b $ref' again once the host's store is writable"
  if [ "$(intent_of "$b")" != on-duty ]; then
    echo "  $b: unparked $ref — its next work once it is back on duty ($(intent_of "$b") by the operator)"
    return 0
  fi
  st="$(box_state "$b")"
  # Not started, nor woken, on a fleet whose repository is not settled
  # (#1013 r4, fleet_repo_gate): recorded on the host, it waits for the gate.
  local problem; problem="$(task_fleet_unsettled)"
  if [ -n "$problem" ]; then
    [ "$st" != running ] || task_stage "$b" || echo "  $b: its task orders could not be staged now — its next wake stages them"
    echo "  $b: unparked $ref — its next work, recorded on the host; not $([ "$st" = running ] && echo woken || echo started) while this fleet's repository is not settled ($problem) — the host tick takes it up once it is"
    return 0
  fi
  if [ "$st" = stopped ]; then member_bring_up "$b" >/dev/null || true; st="$(box_state "$b")"; fi
  if [ "$st" != running ]; then
    echo "  $b: unparked $ref — its next work; its box is $st, so it is taken up on its next wake"
    return 0
  fi
  task_stage "$b" || echo "  $b: its task orders could not be staged now — its next wake stages them"
  local urc=0
  task_unboard_run "$b" "$ref" || urc=$?
  [ "$urc" -ne 3 ] || die "$ref is no longer $b's claim — dropped, nothing to unpark"
  # A re-stage it owes (#1014) comes first (#1013 r7): woken now, it would
  # take the claim up on the old repository's staging.
  if restage_owed "$b"; then
    echo "  $b: unparked $ref — its next work, recorded; it is woken for it once re-staged with its fleet's repository"
    return 0
  fi
  task_order_get "$b" || tick_wake "$b" "unpark#$ref"
  echo "  $b: unparked $ref — its next work; woken for it now"
}

cmd_finish() {
  max_args finish 1 "$@"
  local b="${1:-}"
  member_guard finish "$b"
  [ "$(intent_of "$b")" != off-duty ] || die "$b is off duty — it claims nothing already ('crew hire $b' puts it back on duty)"
  if [ -n "$(claims_hold_of "$b")" ]; then
    echo "  $b: no new claims already — 'crew start $b' lifts it"
    return 0
  fi
  claims_hold_set "$b" || die "could not write $b's hold"
  if [ "$(box_state "$b")" = running ]; then
    task_stage "$b" || echo "  $b: its hold could not be staged now — its next wake stages it, before any claim"
  else
    # Down (or asleep): its disk holds the old orders. Marked, so whatever
    # starts it stages the hold before its crontab is live (#1013 r4).
    task_unstaged_mark "$b"
  fi
  echo "  $b: no new claims — it stays on duty, finishes what it holds and claims nothing new; 'crew start $b' lifts it"
}

# The last command is the status source returns, under set -e (#1058).
:
