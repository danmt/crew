# cli/lib/tick-run.sh — the host tick: its records and wake reasons,
# tick_run, admission, crew engine, tick and maintain.
# Sourced by cli/crew; no module runs on its own (#1058).
# shellcheck shell=bash


# --- The host tick (#759) -----------------------------------------------------
#
# One board read per repository per tick, on this host; a box is started only
# when the board moved since its member last saw it AND the move names work
# the member's roles own AND the store's memory of the member (its ledgers,
# breakers and budgets) does not already answer it; a running box that bought
# no session for IDLE_TICKS_BEFORE_STOP ticks is drained to the store and
# stopped; at most FLEET_MAX_RUNNING boxes run at once and the rest are held,
# visibly. The decision is shared/lib/host/wake.sh; this is the acting half.
#
# What a tick logs is the whole product: every start names its why= (the
# same token the box's SESSION END lines will carry), every hold names the
# cap, every veto names its reason, every stop names the idle count. A tick
# that is silent is a tick that found nothing — and says so, once.
TICK_DIGEST_DIR() { printf '%s/store/wake' "$CONFIG_DIR"; }
tick_digest_file() { # MEMBER REPO
  printf '%s/%s.%s.digest' "$(TICK_DIGEST_DIR)" "$1" "$(printf '%s' "$2" | tr '/' '_')"
}
# The pre-#898 marker's path, kept for the readers that name it (the floor's
# suites, an older floor): a member's hold is its intent now (intent.sh).
tick_paused_file() { intent_legacy_file "$1"; }
# tick_unreadable_count REPO INC — consecutive ticks REPO's board was
# unreadable: INC=1 counts one more and prints the count, INC=0 clears it.
tick_unreadable_count() {
  local f n=0
  f="$(TICK_DIGEST_DIR)/$(printf '%s' "$1" | tr '/' '_').unreadable"
  if [ "$2" -eq 0 ]; then rm -f "$f"; echo 0; return 0; fi
  n="$(cat "$f" 2>/dev/null || echo 0)"; case "$n" in ''|*[!0-9]*) n=0 ;; esac
  n=$((n + 1)); printf '%s\n' "$n" >"$f"; echo "$n"
}

# tick_conf_knobs — the fleet's own knobs, read the way the engine layers
# them (defaults, then fleet.conf over them), in THIS shell: these four are
# host-side numbers and nothing else from those files is read here.
tick_conf_knobs() {
  local line
  # The label names too: wake_reasons reads an issue's labels by the conf's
  # names (a renamed `ready` is still the builder's queue, and not a stray for
  # triage), with the defaults the engine ships (#763 round 4).
  for line in FLEET_MAX_RUNNING HOST_MAX_RUNNING IDLE_TICKS_BEFORE_STOP HOST_TICK_READY_S BUDGET_WINDOW TICK_BLIND_TICKS \
              LABEL_NEEDS_TRIAGE LABEL_READY LABEL_CLAIMED LABEL_BLOCKED LABEL_EPIC LABEL_ATTENTION LABEL_NEEDS_HUMAN; do
    eval "$line=\"\$(tick_conf_value $line)\""
  done
  # HOST_MAX_RUNNING is the host's (host.conf, #935): a fleet that still sets
  # its own is read as a stand-in only, and the host pass says so.
  : "${FLEET_MAX_RUNNING:=2}" "${IDLE_TICKS_BEFORE_STOP:=3}" "${HOST_TICK_READY_S:=180}" "${BUDGET_WINDOW:=86400}" "${TICK_BLIND_TICKS:=3}"
  : "${LABEL_NEEDS_TRIAGE:=needs-triage}" "${LABEL_READY:=ready}" "${LABEL_CLAIMED:=claimed}" "${LABEL_BLOCKED:=blocked}" "${LABEL_EPIC:=epic}" "${LABEL_ATTENTION:=attention}" "${LABEL_NEEDS_HUMAN:=state:needs-human}"
}
# host_other_running — how many boxes the host's OTHER fleets are running:
# every member of every other fleet definition (fleet_dirs) whose box reads
# running or frozen. A box listed by two fleets is refused elsewhere; here it is
# counted once, for the fleet that is not this one.
host_other_running() {
  local id dir name n=0
  while IFS=$'\t' read -r id dir; do
    [ "$dir" != "$CONFIG_DIR" ] || continue
    while read -r name; do
      [ -n "$name" ] || continue
      # Every box that holds its memory, as this fleet's own count reads
      # (#898): a held member still finishing its run, and a frozen one.
      case "$(box_state "$name")" in running|frozen) n=$((n + 1)) ;; esac
    done <<<"$(roster_names_in "$dir")"
  done < <(fleet_dirs)
  printf '%s\n' "$n"
}

# tick_woken_file MEMBER — what the host woke this member for, one
# `reason ts idle ctx` line per reason: the reason as wake_reasons named it,
# the board's timestamp it carried, the member's idle count at the wake, and
# what else its answer rested on (wake_reason_ctx).
tick_woken_file() { printf '%s/%s.woken' "$(TICK_DIGEST_DIR)" "$1"; }

# tick_merge_settle REPO ROWS — the board's rows with every `unknown` merge
# state read as that PR's last definite one, remembered per repository in
# the wake directory (a PR never seen definite reads `ok`). GitHub answers
# UNKNOWN while it recomputes after main moves, so a conflicting PR would read
# conflict, unknown, conflict — two context changes, two wakes or boots of a
# builder that had passed, for one push to main (#763 round 7).
# The cache is also the host's list of the board's open PRs, for the
# sentinel (#981, floor/sentinel.py): `<num> <state> [<head>]` per PR, and a
# `# truncated` line when the read hit WAKE_PR_LIMIT (more may be open).
tick_merge_settle() {
  local f tmp
  f="$(TICK_DIGEST_DIR)/$(printf '%s' "$1" | tr '/' '_').merge"; tmp="$f.tmp"
  awk -v cache="$f" -v out="$tmp" -v limit="${WAKE_PR_LIMIT:-100}" '
    BEGIN { while ((getline line < cache) > 0) { split(line, p, " "); known[p[1]] = p[2] } }
    $1 == "P" && NF >= 7 {
      if ($7 == "unknown") $7 = (($2 in known) ? known[$2] : "ok")
      seen[$2] = $7; if (NF >= 12 && $12 != "-") head[$2] = $12
      prs++
    }
    { print }
    END {
      for (n in seen) print n, seen[n] ((n in head) ? " " head[n] : "") > out
      if (prs >= limit) print "# truncated" > out
    }
  ' <<<"$2"
  if [ -f "$tmp" ]; then mv -f "$tmp" "$f"; else : >"$f"; fi
}

# tick_reason_ctx LOGIN REASON — wake_reason_ctx against the board this
# tick read for the reason's repository (ROWS, tick_run's).
tick_reason_ctx() {
  local item="${2#*#}"
  wake_reason_ctx "$1" "${ROWS[${item%#*}]:-}" "$2"
}

# tick_woken_record MEMBER SURVIVING IDLE LOGIN — remember the reasons this
# wake was for (the newest line per reason wins; the file stays bounded).
tick_woken_record() { tick_woken_lines "$@" | tick_woken_commit "$1"; }
# tick_woken_lines MEMBER SURVIVING IDLE LOGIN — the lines a wake records, read
# against this tick's boards; split from the write so a candidate the host
# pass admits later records exactly what its fleet pass saw (#935).
tick_woken_lines() {
  local reason ts
  while read -r reason ts; do
    case "$reason" in ''|veto:*) continue ;; esac
    [ "$ts" != - ] || continue
    printf '%s %s %s %s\n' "$reason" "$ts" "$3" "$(tick_reason_ctx "$4" "$reason")"
  done <<<"$2"
}
# tick_woken_commit MEMBER — append stdin's lines to MEMBER's woken file.
tick_woken_commit() {
  local f tmp
  f="$(tick_woken_file "$1")"; tmp="$f.tmp"
  { [ ! -f "$f" ] || cat "$f"; cat; } \
    | awk '{ last[$1] = $0; order[$1] = NR } END { for (k in last) print order[k] "\t" last[k] }' \
    | sort -n | cut -f2- | tail -n 500 >"$tmp" && mv -f "$tmp" "$f"
}

# tick_passed MEMBER SURVIVING IDLE LOGIN — the surviving reasons, with the ones the
# member was ALREADY woken for at this very timestamp and idled through since
# turned into `veto:<reason>:passed`. The builder's `pr#` (its open PR, no
# round owed) and `ready#` (an issue it cannot take while a PR holds its
# slot) are coarse — no ledger answers them — so without this a builder with
# an open PR was woken every tick and never idle-stopped, and a stopped one
# restarted on every unrelated board move (#763 round 5). Passed means: the
# host woke the member for exactly this (reason, timestamp, context), and the
# member's idle count has grown past what it was at that wake and reached
# IDLE_TICKS_BEFORE_STOP — its own precise tick looked and bought nothing. A
# newer timestamp (a review posted, a label moved) is a new reason, and so is
# a changed context (#763 round 6): the PR conflicting or its head going red,
# or — for a ready issue — the member's own PR merging or closing, which frees
# the slot the builder passed on it for. Waits and due cuts carry no
# timestamp and are never set aside this way.
#
# A member whose last run could not log in (tick_auth_dead) has looked at
# nothing: its idle ticks are not a verdict, and nothing is set aside (#880).
tick_passed() {
  local f="" line reason ts wts widle wctx frozen="${5:-}"
  [ "$3" -lt "$IDLE_TICKS_BEFORE_STOP" ] || f="$(tick_woken_file "$1")"
  [ -z "$f" ] || [ -z "$(tick_auth_dead "$1")" ] || f=""
  while IFS= read -r line; do
    [ -n "$line" ] || continue
    read -r reason ts <<<"$line"
    if [ -n "$f" ] && [ -f "$f" ] && [ "${reason#veto:}" = "$reason" ] && [ "$ts" != - ] \
       && [ -z "$(tick_unstaged_repo "$1" "$reason")" ]; then
      wts=""; widle=""; wctx=""
      read -r wts widle wctx < <(awk -v r="$reason" '$1 == r { print $2, $3, $4 }' "$f" | tail -1)
      # FROZEN (a held, stopped member, #763 round 9): its stored idle count
      # cannot grow while the store holds its memory, so a matching wake is
      # passed on the match alone — each item wakes it once per hold.
      if [ -n "${wts:-}" ] && ! [ "$wts" \< "$ts" ] \
         && { [ -n "$frozen" ] || [ "$3" -gt "${widle:-0}" ] 2>/dev/null; } \
         && [ "${wctx:-}" = "$(tick_reason_ctx "$4" "$reason")" ]; then
        echo "veto:$reason:passed"; continue
      fi
    fi
    printf '%s\n' "$line"
  done <<<"$2"
}

# tick_unstaged_repo MEMBER REASON — prints the repository when REASON names
# one the member's box was not staged with (#886), nothing otherwise.
# tick_unstaged_record MEMBER REPOS — `<config>/store/unstaged/<member>`: the
# repositories its box was staged without, for the floor (#898); removed when
# there are none.
tick_unstaged_record() {
  local f="$CONFIG_DIR/store/unstaged/$1"
  if [ -n "$2" ]; then
    mkdir -p "$CONFIG_DIR/store/unstaged" && printf '%s\n' "$2" >"$f"
  else
    rm -f "$f"
  fi
}

# tick_waiting_record MEMBER LOGIN — `<config>/store/waiting/<member>`: the
# issues assigned to the member that carry LABEL_NEEDS_HUMAN on the boards
# this tick read, `repo#num` space-separated — the member asked, and cannot
# move until a person answers (#898). Read from the rows already in hand
# (ROWS, the caller's), so it costs no call; removed when there are none, and
# left as it was on a tick that read no board.
tick_waiting_record() {
  local member="$1" login="$2" label repo out="" f="$CONFIG_DIR/store/waiting/$1"
  [ "${#ROWS[@]}" -gt 0 ] || return 0
  [ -n "$login" ] || { rm -f "$f"; return 0; }
  label="$(tick_conf_value LABEL_NEEDS_HUMAN)"; label="${label:-state:needs-human}"
  for repo in "${!ROWS[@]}"; do
    out="$out $(printf '%s\n' "${ROWS[$repo]}" | awk -v r="$repo" -v l="$label" -v me="$login" '
      $1 == "I" { nl = split($4, ls, ","); na = split($5, as, ",")
        hl = 0; for (i = 1; i <= nl; i++) if (ls[i] == l) hl = 1
        hm = 0; for (i = 1; i <= na; i++) if (as[i] == me) hm = 1
        if (hl && hm) printf "%s#%s ", r, $2 }')"
  done
  out="$(printf '%s' "$out" | tr -s ' ' | sed 's/^ //; s/ $//')"
  if [ -n "$out" ]; then
    mkdir -p "$CONFIG_DIR/store/waiting" && printf '%s\n' "$out" >"$f"
  else
    rm -f "$f"
  fi
}

tick_unstaged_repo() {
  local f="$CONFIG_DIR/store/staged/$1.repos" repo
  [ -f "$f" ] || return 0
  repo="$(cut -d'#' -f2 <<<"$2")"
  [ -n "$repo" ] || return 0
  grep -qxF "$repo" "$f" || printf '%s\n' "$repo"
}

# tick_auth_dead MEMBER — prints why when the member's latest stored run
# could not log in (its own `cannot resolve own login`, or gh or its vendor
# rejecting it), nothing otherwise. Such a run looked at no work: the host
# must not read its idle ticks as "bought nothing" (#880).
tick_auth_dead() {
  local run why=""
  run="$(store_py last-run --box "$1" 2>/dev/null)" || return 0
  grep -q 'cannot resolve own login\|auth: gh rejected us\|auth: vendor rejected us' <<<"$run" || return 0
  grep -q 'auth: gh rejected us\|cannot resolve own login' <<<"$run" && why="gh"
  grep -q 'auth: vendor rejected us' <<<"$run" && why="${why:+$why and }its agent"
  printf '%s\n' "${why:-its logins}"
}

# tick_held_repos SURVIVING — the repositories a budget or a breaker vetoed a
# reason on: the board is NOT marked seen for them, so the reason is read
# again once the window rolls (or the breaker clears) on a quiet board — a
# recorded digest would leave that ready issue unread until the board moved.
tick_held_repos() {
  local line item
  while IFS= read -r line; do
    case "$line" in veto:*:budget-*|veto:*:breaker-*) ;; *) continue ;; esac
    item="${line#veto:}"; item="${item%:*}"; item="${item#*#}"
    printf '%s\n' "${item%%#*}"
  done <<<"$1" | sort -u
}

tick_conf_value() { # KEY — the last assignment wins, fleet.conf after defaults;
  # an `export ` prefix and leading blanks allowed — the floor reads the same
  # (services.conf_value, intent._setting), so one setting has one value.
  { sed -nE "s/^[[:space:]]*(export[[:space:]]+)?$1=//p" "$CREW_ROOT/shared/conf/fleet.defaults.conf"
    [ ! -f "$CONFIG_DIR/fleet.conf" ] || sed -nE "s/^[[:space:]]*(export[[:space:]]+)?$1=//p" "$CONFIG_DIR/fleet.conf"
  } | tail -1 | sed 's/[[:space:]]*$//' | tr -d '"' | tr -d "'"
}

# tick_veto MEMBER ROLES REASONS — wake_veto under the member's own role
# ceilings, in a subshell so the role confs' many variables never reach this
# process (BOX_CPU and friends mean something else here).
tick_veto() {
  local member="$1" roles="$2" reasons="$3" state="${4:-}" role files
  files="$CREW_ROOT/shared/conf/fleet.defaults.conf"
  [ ! -f "$CONFIG_DIR/fleet.conf" ] || files="$files $CONFIG_DIR/fleet.conf"
  for role in $roles; do
    [ ! -f "$CREW_ROOT/shared/conf/roles/$role.conf" ] || files="$files $CREW_ROOT/shared/conf/roles/$role.conf"
  done
  (
    # Only the BUDGET_* lines, in file order so fleet.conf and the role confs
    # win over the defaults: the confs carry many more names (BOX_CPU, the
    # timeouts) that mean something else in this process.
    # shellcheck disable=SC2086  # $files is a word list by construction
    eval "$(cat $files | sed -n '/^BUDGET_[A-Z_]*=[0-9]*$/p')"
    wake_veto "$member" "$reasons" "$state"
  )
}

# tick_box_ready NAME SECONDS — wait for a started box's guest to answer.
tick_box_ready() {
  local name="$1" budget="$2" waited=0
  while [ "$waited" -lt "$budget" ]; do
    bxn "$name" true >/dev/null 2>&1 && return 0
    sleep 5; waited=$((waited + 5))
  done
  return 1
}

# tick_wake NAME WHY — hand the box its reason and tick it now rather than
# waiting for its own cron: the first session this wake buys carries why=.
tick_wake() {
  local name="$1" why="$2"
  # Fire and forget: the box's tick runs under ITS lock in the background, so
  # a wake that starts an hour-long build never holds the host lock — every
  # later host tick, the daily restart and the weekly reset run on time.
  bxn "$name" "mkdir -p ~/duty && printf '%s\n' '$why' > ~/duty/.wake-reason && (nohup setsid ~/duty/bin/tick.sh >/dev/null 2>&1 </dev/null &)" >/dev/null 2>&1 \
    || echo "  $name: woke, but the tick could not be launched (its own cron will)"
}

FLEET_REPO_LIFT_DUE=""
tick_run() { # DRY_RUN
  # The host's hold lifted, and owed members re-staged, under this run's lock
  # (#1028 r10 F1, fleet_repo_gate).
  [ "$1" -eq 1 ] || [ -z "$FLEET_REPO_LIFT_DUE" ] || fleet_repo_hold_lift ""
  local dry="$1" repo rows prev name _agent roles _rest login reasons surviving why state idle idle_raw idle_probe line miss WAKE_LEDGER_LIVE held_repos
  local WAKE_STATES_LIVE WAKE_STATES_LIVE_READ mem_held mem_frozen auth_dead unstaged intent loggedout nodigest _sl_since _sl_why
  local running=0 started=0 stopped=0 held=0 woke=0 vetoed=0 quiet=0 blind=0 pstate ust arc ref
  local -A ROWS=() DIGEST=()
  mkdir -p "$(TICK_DIGEST_DIR)" "$CONFIG_DIR/store/intent"
  store_py init >/dev/null 2>&1 || true
  tick_conf_knobs
  # The host reads the boards as the engine's GitHub App (#864), or with its
  # own gh login when it has none. With neither every board is unreadable,
  # and a tick that cannot see the board neither wakes nor stops: stopping on
  # blindness would read a dead credential as a quiet fleet.
  if ! engine_configured && ! gh auth status >/dev/null 2>&1; then
    echo "  the engine has no GitHub App and gh is not logged in on this host — no board can be read, so this tick wakes nothing and stops nothing (the floor: Credentials → Engine)"
    blind=1
  fi
  # The review sleep's clock and authors (#1061): a sleeper slept as of the
  # board read below, and the fleet's own logins are read once a tick.
  # shellcheck disable=SC2034  # read by wake.sh's review sleep, under tick_run's scope
  local TICK_BOARD_AT WAKE_FLEET_LOGINS WAKE_HUMAN WAKE_IGNORE WAKE_PANEL
  # shellcheck disable=SC2034  # read by wake.sh's review sleep, under tick_run's scope
  TICK_BOARD_AT="$(date -u +%Y-%m-%dT%H:%M:%SZ)"; wake_fleet_logins_load
  # 1. One read per repository, for the whole fleet.
  while IFS= read -r repo; do
    [ -n "$repo" ] || continue
    [ "$blind" -eq 0 ] || break
    # The App's token for this owner, minted here so the board's reads (forks)
    # share it. An App that cannot read the owner is said by name.
    ENGINE_LAST_ERROR=""
    local read_err
    read_err="$(mktemp)"
    if ! engine_prime "$repo" || ! rows="$(wake_board_rows "$repo" 2>"$read_err")"; then
      [ -z "$ENGINE_LAST_ERROR" ] || echo "  $repo: $ENGINE_LAST_ERROR"
      [ ! -s "$read_err" ] || echo "  $repo: $(tail -n1 "$read_err")"
      rm -f -- "$read_err"
      # Blind for a tick or two is a hiccup; blind for TICK_BLIND_TICKS running
      # is a repository the host cannot read (renamed, private to this login,
      # gone), and holding every idle box up for it would keep the fleet fully
      # up until somebody noticed. Past that count the repository is said and
      # set aside, and the rest of the fleet converges on the boards it can see.
      miss="$(tick_unreadable_count "$repo" 1)"
      if [ "$miss" -ge "${TICK_BLIND_TICKS:-3}" ]; then
        echo "  $repo: board unreadable for $miss ticks — not holding the fleet for it (a renamed or inaccessible repository: fix the registry, or the engine's App — Credentials → Engine)"
      else
        echo "  $repo: board unreadable this tick — no change assumed, and no box is stopped on a tick that could not see the board"
        blind=1
      fi
      continue
    fi
    rm -f -- "$read_err"
    tick_unreadable_count "$repo" 0 >/dev/null
    rows="$(tick_merge_settle "$repo" "$rows")"
    ROWS[$repo]="$rows"
    DIGEST[$repo]="$(printf '%s\n' "$rows" | wake_digest)"
  done <<<"$(tick_registry)"
  # 2. Who is running now: every box that holds its memory, a member the
  # operator holds included — a stopping one still runs its last run, and a
  # paused one is frozen in RAM (#898). A held member that is stopped holds
  # nothing and never counts.
  while read -r name _rest; do
    [ -n "$name" ] || continue
    case "$(box_state "$name")" in running|frozen) running=$((running + 1)) ;; esac
  done <<<"$(read_roster)"
  # The host decides who starts (#935): a stopped member with a reason is a
  # CANDIDATE, written to a run that the host pass ranks with every other
  # fleet's — under the schedule's walk the walker does, after the last fleet;
  # a tick for one fleet does it itself, once its members are decided. The
  # host's memory is one pool however many fleets share it (#814).
  local run="${CREW_SCHED_RUN:-}" own_run=0 order=0 candidates=0 fleet_id fidx cls prio ccpu cmem legacy
  fleet_id="$(sched_fleet_id)"; fidx="$(sched_fleet_index "$fleet_id")"
  local planner_home="" svc_box=""
  [ "$fleet_id" != "$SCHED_PLANNER_FLEET" ] || planner_home="$(production_registry | head -1)"
  # A chair as a service (#994): while its switch names a box, the chair's
  # box is never woken nor a candidate — the service answers.
  ! svc_is_role "$fleet_id" || svc_box="$(svc_box "$fleet_id" "$CONFIG_DIR")"
  # ...unless the service cannot be woken yet — its box has no unit, set up
  # before #1040 (svc_unit_why): then the chair's box answers, as with the
  # switch unset — its staging says so (stage_fleet_definition), so its duty
  # answers — until `crew <role> init --service` is re-run.
  local svc_broken=""
  if [ -n "$svc_box" ] && svc_broken="$(svc_unit_why "$fleet_id" "$CONFIG_DIR")" && [ -n "$svc_broken" ]; then
    echo "  the $fleet_id service in $svc_box cannot be woken ($svc_broken) — the $fleet_id box answers meanwhile"
    svc_box=""
  fi
  # A box re-staged for it (below) is marked so, once; the marks go once the
  # service can be woken again (or is off), so a later breakage re-stages.
  ! svc_is_role "$fleet_id" || [ -n "$svc_broken" ] || rm -f "$CONFIG_DIR"/service/restaged.*
  if [ -z "$run" ]; then
    run="$(sched_run_new)" || die "cannot create the host scheduler's run under $(sched_dir)"
    own_run=1
  fi
  legacy="$(tick_conf_value HOST_MAX_RUNNING)"
  [ -z "$legacy" ] || printf '%s %s\n' "$fleet_id" "$legacy" >>"$run/legacy-caps"
  # 3. Each member, against the boards that moved since it last looked.
  while read -r name _agent roles _rest; do
    [ -n "$name" ] || continue
    if [ -n "$svc_box" ]; then
      # Never woken, never a candidate; a box found up (started by hand) is
      # staged the switch and stopped once idle — the box's own idle-stop,
      # which a chair's box otherwise never has.
      echo "  $name: the $fleet_id runs as a service in $svc_box — its box is not woken"
      case "$(box_state "$name")" in
        running)
          if svc_standdown "$fleet_id" "$name" "$dry" | sed 's/^/  /' && [ "$dry" -eq 0 ]; then stopped=$((stopped + 1)); running=$((running - 1)); fi ;;
        frozen) echo "  $name: paused (frozen) — left alone; crew resume, and the next tick stops it" ;;
      esac
      continue
    fi
    roles="${roles//,/ }"
    intent="$(intent_of "$name")"
    # A mechanic box answering for a service that cannot (above), up and on
    # duty: staged again, once (service/restaged.<box>), so its own duty, told
    # to stand down, answers again. A box held off is not touched.
    if [ -n "$svc_broken" ] && [ "$dry" -eq 0 ] && [ "$intent" = on-duty ] \
       && [ ! -e "$CONFIG_DIR/service/restaged.$name" ] && [ "$(box_state "$name")" = running ]; then
      if tick_restage "$name" >/dev/null; then
        mkdir -p "$CONFIG_DIR/service" && : >"$CONFIG_DIR/service/restaged.$name"
      else
        echo "  $name: could not be re-staged — its duty may still stand down"
      fi
    fi
    if [ "$intent" != on-duty ]; then
      # The operator's intent HOLDS (#898): nothing here starts the member,
      # and its board is not read for it. What is left for the tick is to
      # finish what the operator asked: a stopping member, or one going off
      # duty, is stopped once its run ends.
      state="$(box_state "$name")"
      local by="the operator"
      [ "$(intent_line "$name" | awk '{print $3}')" != "$FLEET_REPO_HOLD_ACTOR" ] || by="the host's hold (#1014)"
      case "$intent:$state" in
        paused:frozen) echo "  $name: paused since $(intent_line "$name" | awk '{print $2}') — left frozen" ;;
        paused:running)
          if restage_owed_tried "$name"; then
            # Its resume's re-stage failed (#1028 r8 D): the pause is kept,
            # and the box goes down once its run ends.
            read -r pstate _ <<<"$(drain_probe "$name")"
            if [ "$pstate" != idle ]; then
              echo "  $name: paused, its re-stage failed — finishing the run it is in ($pstate); taken down once idle"
            elif [ "$dry" -eq 1 ]; then
              echo "  $name: paused, its re-stage failed — would be drained and stopped"
            elif member_stop_now "$name" >/dev/null; then
              echo "  $name: paused, its re-stage failed — drained and stopped; fix that, then crew start $name"
              stopped=$((stopped + 1)); running=$((running - 1))
            else
              echo "  $name: paused, its re-stage failed — stop FAILED"
            fi
          else
            echo "  $name: paused, but running (thawed outside crew?) — left alone; crew pause or crew resume says which"
          fi ;;
        paused:stopped)
          if restage_owed_failed "$name"; then
            echo "  $name: paused, its box down: its re-stage with the fleet's repository failed ($(restage_owed_reason "$name")) — fix that, then crew start $name"
          elif restage_owed_tried "$name"; then
            echo "  $name: paused, its box down: its re-stage with the fleet's repository failed this time ($(restage_owed_reason "$name")) — crew resume $name tries it again"
          else
            [ "$dry" -eq 1 ] || intent_set "$name" stopped
            echo "  $name: paused, but the box is $state — its frozen state did not survive (a host restart?); held as stopped"
          fi ;;
        paused:*)
          # A freeze lives in the host's memory: after a host restart the box
          # is stopped and its session gone. Held, and said, never read asleep.
          [ "$dry" -eq 1 ] || intent_set "$name" stopped
          echo "  $name: paused, but the box is $state — its frozen state did not survive (a host restart?); held as stopped" ;;
        stopped:running|off-duty:running)
          read -r pstate _ <<<"$(drain_probe "$name")"
          if [ "$pstate" != idle ]; then
            echo "  $name: $intent — finishing the run it is in ($pstate); stopped once it is idle"
          elif [ "$dry" -eq 1 ]; then
            echo "  $name: $intent — would be drained and stopped"
          elif [ "$intent" = off-duty ]; then
            if unhire_finish "$name"; then stopped=$((stopped + 1)); running=$((running - 1)); fi
          elif ! ( CREW_DRAIN_HOLD=1 cmd_drain "$name" ) >/dev/null 2>&1; then
            echo "  $name: stopped by $by — drain failed; not stopping a box whose evidence the store does not hold"
          elif box down "$name" </dev/null; then
            sleep_note_stop "$name" 1
            # The stop stays whose it was: the operator's, or the host's
            # hold (#1014), which only the host lifts.
            CREW_ACTOR="$(intent_line "$name" | awk '{print $3}')" intent_set "$name" stopped
            echo "  $name: stopped by $by — drained and stopped"; stopped=$((stopped + 1)); running=$((running - 1))
          else
            drain_hold_release "$name"
            echo "  $name: stopped by $by — stop FAILED"
          fi ;;
        *) echo "  $name: $intent by $by — left alone" ;;
      esac
      continue
    fi
    # A park or cancel under way (#1013): finishing it is the tick's whole
    # business with a running member — the run it landed in ends first, or at
    # the deadline — so it is woken for nothing else and never stopped idle.
    # One whose box is not running is said, and woken as any member is.
    # One that has failed TASK_ORDER_MAX_FAILS times is the operator's (Needs
    # you) and no longer holds the member: it works on, the order retried.
    # Orders the host could not stage hold it the same way, until they are.
    task_conf
    # Past TASK_ORDER_MAX_FAILS such ticks it is the operator's (Needs you):
    # stopped once idle, and not started again for work until they are.
    if [ -e "$(task_dir)/$name.unstaged" ] && [ "$(box_state "$name")" = running ] && [ "$dry" -eq 0 ]; then
      arc=0
      task_cron_arm "$name" >/dev/null || arc=$?
      if [ "$arc" -ne 1 ]; then
        echo "  $name: its task orders are staged again"
      else
        ust=$(( $(task_unstaged_ticks "$name") + 1 ))
        echo "$ust" >"$(task_dir)/$name.unstaged" 2>/dev/null || true
        if [ "$ust" -lt "$(task_order_max_fails)" ]; then
          echo "  $name: its task orders could NOT be staged ($ust of $(task_order_max_fails)) — held (crontab paused, no wake) until they are"
          continue
        fi
        read -r pstate _ <<<"$(drain_probe "$name")"
        if [ "$pstate" != idle ]; then
          echo "  $name: its task orders could NOT be staged ($ust ticks) — held; stopped once the run it is in ends ($pstate)"
          continue
        fi
        if ! ( CREW_DRAIN_HOLD=1 cmd_drain "$name" ) >/dev/null 2>&1; then
          echo "  $name: its task orders could NOT be staged ($ust ticks), and its drain failed — held, not stopped"
          continue
        fi
        box down "$name" </dev/null || { drain_hold_release "$name"; echo "  $name: its task orders could NOT be staged; stop FAILED"; continue; }
        sleep_note_stop "$name" 1
        sched_awake_drop "$name"
        running=$((running - 1)); stopped=$((stopped + 1))
        echo "  $name: its task orders could NOT be staged ($ust ticks) — stopped, and in Needs you; 'crew start $name' tries again"
        continue
      fi
    fi
    if task_order_get "$name"; then
      task_order_progress "$name" "$dry" || true
      if task_order_holds "$name" && [ "$(box_state "$name")" = running ]; then continue; fi
    fi
    # Unparks the box has dispatched leave the host's record (#1013), and a
    # parked claim that is closed or no longer the member's leaves the parked
    # list — at most hourly, one read in the box.
    [ "$dry" -eq 1 ] || [ "$(box_state "$name")" != running ] || task_tick_prune "$name"
    # An unpark's board half still owed (#1013): its comment, then the
    # `set-aside` label off — retried every tick until it lands.
    if [ "$dry" -eq 0 ] && [ "$(box_state "$name")" = running ]; then
      while read -r ref _; do
        [ -n "$ref" ] && { task_unboard_run "$name" "$ref" || true; }
      done < <(task_list_refs "$name" unboard)
    fi
    login="$(store_py state --box "$name" --name .identity 2>/dev/null | head -1 | tr -d '\r')"
    reasons=""
    state="$(box_state "$name")"
    # A running box's waits and due cuts, live (#763 round 5): the store's
    # copy keeps a resumed wait or a made cut until the next full pull. A box
    # that does not answer leaves the store's copy as the answer.
    WAKE_STATES_LIVE=""; WAKE_STATES_LIVE_READ=""
    if [ "$state" = running ] && WAKE_STATES_LIVE="$(bxn "$name" "$(wake_live_states_sh)" 2>/dev/null)"; then
      WAKE_STATES_LIVE="$(printf '%s' "$WAKE_STATES_LIVE" | tr -d '\r')"; WAKE_STATES_LIVE_READ=1
    fi
    for repo in "${!ROWS[@]}"; do
      prev="$(cat "$(tick_digest_file "$name" "$repo")" 2>/dev/null || true)"
      [ "${DIGEST[$repo]}" != "$prev" ] || continue
      reasons="$reasons$(WAKE_PLANNER_HOME="$planner_home" wake_reasons "$roles" "$login" "$repo" "${ROWS[$repo]}")"$'\n'
    done
    # The planner's daily planning pass (#938), by the host's clock: due once a
    # day from PLANNER_PLAN_HOUR until a wake carries it.
    case " $roles " in *" planner "*) ! planner_plan_due "$name" || reasons="$reasons"$'plan#daily -\n' ;; esac
    # The sentinel (#941): every finding its instruments hold open, by when it
    # opened; its .seen-sentinel ledger vetoes one it has diagnosed.
    case " $roles " in *" sentinel "*) reasons="$reasons$(sentinel_py list --state "$HOST_STATE_DIR" --json 2>/dev/null | jq -r '.[] | "finding#\(.id) \(.since)"' 2>/dev/null)"$'\n' ;; esac
    # A member whose memory the store holds (a reset's write-back failed,
    # #763 round 7) is said every tick, and a STOPPED one's stored waits and
    # due cuts are not read: they are frozen at the restore, and a past-due
    # copy would boot it to idle and be stopped again, every few ticks. A
    # running one's are read live, above.
    mem_held="$(store_py memory-held --box "$name" 2>/dev/null | head -1)"
    # A deep sleeper started by some other route (#993): its write-back is
    # finished here, before the wake below can hand it work.
    if [ -n "$mem_held" ] && [ "$state" = running ] && sleep_is_asleep "$name" && [ "$dry" -eq 0 ]; then
      if sleep_wake_finish "$name"; then mem_held=""; fi
    fi
    if [ -n "$mem_held" ] && sleep_is_asleep "$name"; then
      read -r _sl_since _sl_why _ <<<"$(sleep_line "$name")"
      echo "  $name: deep asleep since $(date -u -d "@$_sl_since" +%Y-%m-%dT%H:%MZ 2>/dev/null || echo '?') ($_sl_why) — its memory is held in the store and written back when it wakes on work"
    elif [ -n "$mem_held" ]; then
      echo "  $name: memory HELD since $mem_held — a reset's write-back is owed (re-run: crew reset $name); its stored waits and cuts are not read while it is stopped"
    fi
    # A deep sleeper's held memory is NOT frozen at a restore (#993 r1): it
    # was drained just before the sleep and is the member's truth, so its
    # stored waits and due release cuts are read as any stopped member's —
    # a sleeper is woken for them on time. Only a reset's hold is frozen.
    mem_frozen="$mem_held"
    if [ -n "$mem_held" ] && [ "$state" != running ] && sleep_is_asleep "$name"; then mem_frozen=""; fi
    if [ -z "$mem_frozen" ] || [ -n "$WAKE_STATES_LIVE_READ" ]; then
      reasons="$reasons$(wake_wait_reasons "$name")"$'\n'
      reasons="$reasons$(wake_release_reasons "$name")"$'\n'
    fi
    reasons="$reasons$(wake_review_reasons "$name" "$state" "$login" "$dry")"$'\n'   # asleep in review (#1061)
    reasons="$(printf '%s' "$reasons" | sed '/^$/d')"
    # The operator's task orders (#1013): a parked claim's pull requests wake
    # nothing, nor does a ready issue under the no-new-claims hold or one
    # cancelled on this member lately; an order on a sleeping box is a reason
    # of its own, so the box is started for it as for any work.
    reasons="$(printf '%s\n' "$reasons" | task_wake_filter "$name")"
    if [ "$state" != running ] && [ "$(task_unstaged_ticks "$name")" -ge "$(task_order_max_fails)" ]; then
      [ -z "$reasons" ] || echo "  $name: not started for work — its task orders could not be staged (Needs you); 'crew start $name' tries again"
      reasons=""
    elif task_order_holds "$name" && [ "$state" != running ]; then
      reasons="${reasons:+$reasons$'\n'}order#$ORDER_REF -"
    elif [ "$state" != running ] && ref="$(task_unboard_due "$name")" && [ -n "$ref" ]; then
      # An unpark whose board half is owed (#1013 r5) — one recorded while
      # the fleet's gate held its start among them — starts it, as an order
      # does; admission lands the board half before the session.
      reasons="${reasons:+$reasons$'\n'}unpark#$ref -"
    fi
    # A running box's ledgers, live: the store's copy is as old as its last
    # drain or floor poll, so a triage box on a busy board would keep an
    # unvetoed `triage#` for an issue its session already left for a person —
    # woken every tick, never idle-stopped (#763 round 4). A box that does
    # not answer leaves the store's copy as the answer.
    WAKE_LEDGER_LIVE=""
    # shellcheck disable=SC2034  # read in shared/lib/host/wake.sh
    [ "$state" != running ] || [ -z "$reasons" ] \
      || WAKE_LEDGER_LIVE="$(bxn "$name" 'cat ~/duty/.seen-* 2>/dev/null' 2>/dev/null | tr -d '\r')"
    surviving="$(tick_veto "$name" "$roles" "$reasons" "$state")"
    idle=0; idle_probe=-
    if [ "$state" = running ]; then
      # Probed in the same call (#1061, wake_review_idle_sh): `free`, or
      # `busy` while an operator's session or a run holding the duty's lock
      # works (that run has not counted yet); nothing when the answer is cut.
      idle="$(bxn "$name" "$(wake_review_idle_sh)" 2>/dev/null | tr -d '\r')"
      idle_probe="$(sed -n 2p <<<"$idle")"
      idle="$(head -1 <<<"$idle")"
    else
      # The count the box carried when it was drained and stopped: a box
      # stopped for idleness is not started again for the same coarse reason
      # (it would be stopped again two ticks later — a boot every ten minutes
      # on an active board). A session resets the count.
      idle="$(store_py state --box "$name" --name .idle-ticks 2>/dev/null | head -1 | tr -d '\r')"
    fi
    # The count as read, for wake_review_seen after the filter below: never
    # the 0 an unanswered read stands in for.
    idle_raw="$idle"
    case "$idle" in ''|*[!0-9]*) idle=0 ;; esac
    # A held, stopped member's stored count is frozen at the restore (#763
    # round 8): it is read as idle, so only a reason that names an item
    # starts it — the coarse `board#` never boots it on every move.
    if [ -n "$mem_frozen" ] && [ "$state" != running ] && [ "$idle" -lt "$IDLE_TICKS_BEFORE_STOP" ]; then
      idle="$IDLE_TICKS_BEFORE_STOP"
    fi
    surviving="$(tick_passed "$name" "$surviving" "$idle" "$login" "$([ -z "$mem_frozen" ] || [ "$state" = running ] || echo frozen)" | wake_review_filter "$name" "$state" "$login" "$dry")"
    # When a builder last worked, for its next review sleep (#1061): the
    # count as read and the probe beside it. After the filter, so a record
    # it dropped without a wake (the claim now needs a human) moves no stamp:
    # a comment made before that tick is still owed (H1).
    wake_review_seen "$name" "$state" "$idle_raw" "$idle_probe" "$dry" "$roles"
    held_repos="$(tick_held_repos "$surviving")"
    while IFS= read -r line; do
      case "$line" in veto:*) echo "  $name: veto ${line#veto:}"; vetoed=$((vetoed + 1)) ;; esac
    done <<<"$surviving"
    why="$(wake_why "$surviving")"
    # Triage's coarse `board#` reason fires on any movement at all. A triage
    # box that was woken for it IDLE_TICKS_BEFORE_STOP times and bought no
    # session each time has answered: the movement is not its work. The
    # reasons that name an item are never set aside this way — a stopped
    # box's stored count would otherwise be the last word, and a new
    # needs-triage issue never a wake: only tick_passed sets one aside, by
    # the item and its timestamp (#763 rounds 3 and 5).
    unstaged="$(while read -r r _; do [ -n "$r" ] && [ "${r#veto:}" = "$r" ] && tick_unstaged_repo "$name" "$r"; done <<<"$surviving" | sort -u | paste -sd' ' -)"
    [ -z "$unstaged" ] || echo "  $name: its box was staged without $unstaged — its work there is not set aside; a wake re-stages it"
    # Said to the floor too, as the member's activity (#898).
    [ "$dry" -eq 1 ] || tick_unstaged_record "$name" "$unstaged"
    [ "$dry" -eq 1 ] || tick_waiting_record "$name" "$login"
    auth_dead="$(tick_auth_dead "$name")"
    [ -z "$auth_dead" ] || echo "  $name: its last run had no working login ($auth_dead rejected) — its work is not set aside; set its credentials on the floor (Credentials)"
    if [ -n "$why" ] && [ "$idle" -ge "$IDLE_TICKS_BEFORE_STOP" ] && [ -z "$auth_dead" ] && [ -z "$unstaged" ] \
       && [ -z "$(printf '%s\n' "$surviving" | grep -v '^veto:' | grep -v '^board#' | awk 'NF')" ]; then
      echo "  $name: the board moved, but $idle idle ticks bought nothing for triage — not woken for it again"
      why=""
    fi
    # A login the operator removed (#898): the member cannot work, so it is not
    # woken for work — a start would only fail at login. Its board stays
    # unread for it, so the work is seen once a login is set.
    loggedout="$(logout_services "$name" | tr ' ' '\n' | grep -vx tg | paste -sd' ' -)"
    nodigest=0
    if [ -n "$why" ] && [ -n "$loggedout" ]; then
      echo "  $name: no $loggedout login (removed by the operator) — not woken; set it on the floor or with crew login"
      why=""; nodigest=1
    fi
    if [ -n "$why" ]; then
      case "$state" in
        running)
          # One that owes a re-stage is the lift's (#1028 r10 F2): it ran
          # first, this tick, and left it owed because a run is going, its
          # back-off has not passed, or it failed — not gated again here.
          if [ "$dry" -eq 0 ] && [ -f "$(restage_owed_file "$name")" ]; then
            echo "  $name: not woken (running) why=$why — it owes a re-stage, which the tick's lift makes once its run ends or its back-off passes"
            nodigest=1
          else
          echo "  $name: woke (running) why=$why"
          if [ "$dry" -eq 0 ] && tick_restage_for_duty "$name"; then tick_wake "$name" "$why"; tick_woken_record "$name" "$surviving" "$idle" "$login"
            sched_awake_note "$name" "$fleet_id" "$(sched_why_class "$why")" "$(tick_member_prio "$surviving")" "$why"
            printf '%s\n' "$name" >>"$run/woke"; planner_plan_mark "$name" "$why"
            woke=$((woke + 1)); fi
          fi ;;
        stopped)
          # A candidate (#935): ranked by the host pass with every fleet's,
          # and started there if the host has room. Its digest and its woken
          # record wait for that start: a held member re-reads next tick.
          cls="$(sched_why_class "$why")"; prio="$(tick_member_prio "$surviving")"
          read -r ccpu cmem <<<"$(sched_want_in "$CONFIG_DIR" "$name" || echo "0 0")"
          order=$((order + 1)); candidates=$((candidates + 1))
          printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$fleet_id" "$CONFIG_DIR" "$name" "$cls" "$prio" \
            "$((fidx * 1000 + order))" "${ccpu:-0}" "${cmem:-0}" "$FLEET_MAX_RUNNING" "$running" "$why" >>"$run/candidates"
          {
            printf 'why %s\nidle %s\nlogin %s\n' "$why" "$idle" "${login:--}"
            # The oldest reason's own time (#945): time to wake is measured
            # from it to the admission.
            printf 'since %s\n' "$(awk '$1 !~ /^veto:/ && $2 != "-" && NF >= 2 {print $2}' <<<"$surviving" | sort | head -1)"
            tick_woken_lines "$name" "$surviving" "$idle" "$login" | sed 's/^/woken /'
            for repo in "${!ROWS[@]}"; do
              ! grep -qxF -- "$repo" <<<"$held_repos" || continue
              printf 'digest %s %s\n' "$(tick_digest_file "$name" "$repo")" "${DIGEST[$repo]}"
            done
          } >"$run/payload/$name"
          continue ;;
        *) echo "  $name: state '$state' — left alone; why=$why"; continue ;;
      esac
    else
      if [ "$state" = running ]; then
        if sched_is_chair "$fleet_id"; then
          # A chair's box keeps its slot (#938, #941, #942): awake, buying
          # sessions only on reasons, never stopped for idleness.
          echo "  $name: the $fleet_id — kept awake, idle $idle"
        elif [ "$idle" -ge "$IDLE_TICKS_BEFORE_STOP" ]; then
          if [ "$blind" -eq 1 ]; then
            echo "  $name: idle $idle ticks, but a board was unreadable this tick — not stopped on a blind tick"
            continue
          fi
          # The counter says the DUTY bought nothing; the lock says whether a
          # session is running right now — one the box's own cron started
          # since the counter was written. Busy is never stopped.
          read -r pstate _ <<<"$(drain_probe "$name")"
          if [ "$pstate" != idle ]; then
            echo "  $name: idle $idle ticks, but a duty holds its lock ($pstate) — not stopped mid-session"
            continue
          fi
          echo "  $name: stopping after $idle idle ticks (drained to the store first)"
          if [ "$dry" -eq 0 ]; then
            # In a subshell: a drain that dies (`die`) ends the drain, never
            # the tick for every member after this one.
            if ! ( CREW_DRAIN_HOLD=1 cmd_drain "$name" ) >/dev/null 2>&1; then
              echo "  $name: drain failed — not stopping a box whose evidence the store does not hold"
              continue
            fi
            box down "$name" </dev/null || { drain_hold_release "$name"; echo "  $name: stop FAILED"; continue; }
            sleep_note_stop "$name" 1
            sched_awake_drop "$name"
            wake_review_note "$name" "$login" "$roles"   # asleep in review (#1061)
          fi
          running=$((running - 1)); stopped=$((stopped + 1))
        else
          echo "  $name: idle $idle/$IDLE_TICKS_BEFORE_STOP"
          printf '%s\n' "$name" >>"$run/idle"   # memory held idle (#946)
        fi
      else
        quiet=$((quiet + 1))
      fi
    fi
    # The member has seen these boards: woken, idle, or nothing for it — all
    # but one a budget or a breaker held a reason on, read again next tick.
    [ "$dry" -eq 1 ] || [ "$nodigest" -eq 1 ] || for repo in "${!ROWS[@]}"; do
      ! grep -qxF -- "$repo" <<<"$held_repos" || continue
      printf '%s\n' "${DIGEST[$repo]}" >"$(tick_digest_file "$name" "$repo")"
    done
  done <<<"$(read_roster)"
  # The host copy (#1024): fetched, and fed to every running member.
  mirror_pass "$dry"
  if [ "$own_run" -eq 0 ]; then
    echo "tick: started 0, woke $woke, held $held, stopped $stopped, vetoed $vetoed, nothing-for $quiet, candidates $candidates for the host; running $running of $FLEET_MAX_RUNNING"
    return 0
  fi
  # One fleet's tick: the host pass for its own candidates, weighed against
  # every fleet's awake boxes.
  if [ "$blind" -eq 1 ] && [ "$candidates" -eq 0 ]; then rm -rf -- "$run"
  else
    sched_host_pass "$run" "$dry"
    rm -rf -- "$run"
    started=$SCHED_STARTED; held=$((held + SCHED_HELD)); running=$((running + SCHED_STARTED))
    sentinel_pass "$dry"
    svc_passes "$dry"
    remedy_pass "$dry"
    ask_pass "$dry"
  fi
  echo "tick: started $started, woke $woke, held $held, stopped $stopped, vetoed $vetoed, nothing-for $quiet; running $running of $FLEET_MAX_RUNNING"
  return 0
}

# tick_member_prio SURVIVING — the best priority among a member's reasons
# (#936), each read off this tick's board for its repository; 2 when none says.
tick_member_prio() {
  local reason _ts kind item repo num p best=""
  while read -r reason _ts; do
    case "$reason" in ''|veto:*) continue ;; esac
    kind="${reason%%#*}"; item="${reason#*#}"
    case "$item" in *#*) repo="${item%#*}"; num="${item##*#}" ;; *) continue ;; esac
    p="$(sched_item_prio "${ROWS[$repo]:-}" "$kind" "$num")"
    { [ -z "$best" ] || [ "$p" -lt "$best" ]; } && best="$p"
  done <<<"$1"
  echo "${best:-2}"
}

# planner_plan_due NAME — the planner's daily pass is owed: the host's hour has
# reached PLANNER_PLAN_HOUR and no wake carried plan#daily today (#938).
planner_plan_due() {
  local f hour
  f="$(TICK_DIGEST_DIR)/$1.plan-last"
  [ "$(cat "$f" 2>/dev/null)" != "$(date +%F)" ] || return 1
  hour="$(date +%H)"
  [ "$((10#$hour))" -ge "$((10#$(policy_value PLANNER_PLAN_HOUR)))" ]
}
planner_plan_mark() { # NAME WHY
  case ",$2," in *",plan#daily,"*) date +%F >"$(TICK_DIGEST_DIR)/$1.plan-last" ;; esac
}

# sched_fleet_id — this fleet's id as the host pass names it.
sched_fleet_id() {
  local id dir
  while IFS=$'\t' read -r id dir; do
    [ "$dir" != "$CONFIG_DIR" ] || { echo "$id"; return; }
  done < <(fleet_dirs)
  echo "${FLEET_ID:-default}"
}
sched_fleet_index() {
  local id n=0
  while IFS=$'\t' read -r id _; do
    n=$((n + 1)); [ "$id" != "$1" ] || { echo "$n"; return; }
  done < <(sched_fleets)
  echo 0
}

# tick_admit BOX — the host pass admitted BOX (#935): finish the wake its fleet
# pass decided, in this fleet. Run by sched_admit, never by hand.
tick_admit() {
  local name="$1" run="${CREW_SCHED_RUN:-}" p why
  p="$run/payload/$name"
  if [ -z "$run" ] || [ ! -f "$p" ]; then echo "  $name: nothing to admit (no candidate in this run)"; return 1; fi
  tick_conf_knobs
  why="$(sed -n 's/^why //p' "$p" | head -1)"
  echo "  $name: starting why=$why"
  if sleep_diverged "$name"; then echo "  $name: not started — its last wake diverged (crew disk restore-superseded $name)"; sched_awake_drop "$name"; return 1; fi
  # Backed off after may-pass re-stage failures (#1028 r8 C): not booted,
  # staged, drained and stopped again on every tick.
  local backoff
  if backoff="$(restage_backoff "$name")"; then
    echo "  $name: not started — its re-stage failed $(restage_owed_fails "$name") time(s) in a row; tried again from $backoff"
    sched_awake_drop "$name"; return 1
  fi
  local boot0; boot0="$(date +%s)"
  # The box's sleep lock across the start (#993): a deep sleep of it that is
  # under way finishes first, and one that comes after reads it running.
  if ! sleep_lock "$name" "${SLEEP_START_LOCK_WAIT_S:-120}"; then echo "  $name: not started — a deep sleep of it is in progress; next pass"; sched_awake_drop "$name"; return 1; fi
  if ! box start "$name" </dev/null; then sleep_unlock; echo "  $name: start FAILED"; sched_awake_drop "$name"; return 1; fi
  sleep_unlock
  if ! tick_box_ready "$name" "$HOST_TICK_READY_S"; then
    echo "  $name: started, but its guest did not answer within ${HOST_TICK_READY_S}s — next tick"
    printf '%s %s\n' "$name" "$(( $(date +%s) - boot0 ))" >>"$run/boots"
    # One that owes a re-stage is not left up unstaged (#1028 F3), and the
    # timeout counts toward its back-off (#1028 r9 6): not booted every tick.
    if restage_owed "$name"; then
      box down "$name" </dev/null >/dev/null 2>&1 || true
      [ "$(restage_owed_state "$name")" != owed ] ||
        restage_owed_set "$name" owed "its guest did not answer within ${HOST_TICK_READY_S}s" "$(( $(restage_owed_fails "$name") + 1 ))" "$(date +%s)"
    fi
    return 1
  fi
  # Boot overhead (#946): from `box start` to a guest that answers.
  printf '%s %s\n' "$name" "$(( $(date +%s) - boot0 ))" >>"$run/boots"
  # A deep sleeper's memory goes back before anything else runs in it (#993):
  # one that does not is stopped again, still asleep, rather than let its
  # cron run a duty with none of its ledgers.
  if ! sleep_wake_finish "$name"; then
    box down "$name" </dev/null >/dev/null 2>&1 || true
    sched_awake_drop "$name"
    return 1
  fi
  sleep_note_woke "$name"
  # Its fleet definition as the host holds it now (#886), BEFORE its crontab
  # is live: one that owes a re-stage goes on duty only re-staged (#1014).
  if ! tick_restage_for_duty "$name"; then
    sched_awake_drop "$name"
    return 1
  fi
  # A crontab a pause left commented, on a box resumed while it was stopped,
  # comes back live here; "nothing to resume" is the ordinary answer. Its
  # task orders are staged first (#1013), and an order under way keeps it
  # paused; orders that cannot be staged hold it, and no session is started.
  local armed=0 rest
  task_cron_arm "$name" || { [ "$?" -ne 1 ] || armed=1; }
  # A pool entry rotated while this member slept reaches it now (#774).
  pool_fanout "$name" stale "tick" || true
  if [ "$armed" -ne 0 ]; then return 0; fi
  # An order it was started for (#1013) is finished FIRST; a session for the
  # rest of its reasons starts only once no order holds it — one started
  # beside an order would be ended by the next tick's deadline. Held, the
  # reasons are not marked woken: the tick reads them again once it is done.
  rest="$(printf '%s\n' "${why//,/$'\n'}" | awk 'NF && !/^order#/' | paste -sd, -)"
  ! task_order_get "$name" || task_order_progress "$name" 0 || true
  # An unpark's board half still owed (#1013 r5): landed before the session
  # that takes the claim up, as `crew unpark` does on a running box. One that
  # did not land wakes nothing for its claim (r6): gone (rc 3), there is
  # nothing to take up; failed, `set-aside` is still on it — the next start
  # tries again, up to the cap.
  local uref urc
  while read -r uref _; do
    [ -n "$uref" ] || continue
    urc=0; task_unboard_run "$name" "$uref" || urc=$?
    [ "$urc" -eq 0 ] || rest="$(printf '%s\n' "${rest//,/$'\n'}" | awk -v r="unpark#$uref" 'NF && $0 != r' | paste -sd, -)"
  done < <(task_list_refs "$name" unboard)
  if [ -n "$rest" ]; then
    if task_order_holds "$name"; then
      echo "  $name: the $ORDER_VERB of $ORDER_REF is not finished — no session beside it; the tick finishes it first"
      return 0
    fi
    tick_wake "$name" "$rest"
  fi
  planner_plan_mark "$name" "$why"
  sed -n 's/^woken //p' "$p" | tick_woken_commit "$name"
  local f v
  while read -r f v; do [ -n "$f" ] && printf '%s\n' "$v" >"$f"; done < <(sed -n 's/^digest //p' "$p")
  return 0
}

# --- engine (#864) -------------------------------------------------------------
# The engine's GitHub App: what reads the boards from the host. One per host,
# kept in $HOST_STATE_DIR/engine/ (the floor's Credentials → Engine writes the
# same files). `set` takes the App's private key on STDIN — through the re-run
# as the service account, which could not read the operator's own file — and
# checks it signs for the App before anything is stored. Never read back.
cmd_engine() {
  local verb="${1:-}"
  case "$verb" in
    "")
      [ "$#" -le 1 ] || usage_error "usage: $(synopsis_of engine)"
      command -v python3 >/dev/null 2>&1 || die "python3 is required for the engine's App"
      echo "engine: $(engine_describe)"
      local js
      js="$(engine_py status)" || js=""
      if grep -q '"configured": true' <<<"$js"; then
        printf '%s' "$js" | python3 -c 'import json,sys; s=json.load(sys.stdin); print("  its page:    %s\n  install it:  %s" % (s.get("html_url") or "-", s.get("install_url") or "-"))'
      fi ;;
    set)
      # --installation OWNER=ID pins the installation the maintainer's token
      # is minted from (#985); without one it is looked up per repository.
      local set_usage="usage: crew engine set <app-id> [--installation <owner>=<id>]... < private-key.pem"
      [ "$#" -ge 2 ] || usage_error "$set_usage"
      local app_id="$2" a
      local -a pins=()
      shift 2
      while [ "$#" -gt 0 ]; do
        a="$1"
        case "$a" in
          --installation) [ "$#" -ge 2 ] || usage_error "$set_usage"; pins+=(--installation "$2"); shift 2 ;;
          --installation=*) pins+=(--installation "${a#--installation=}"); shift ;;
          *) usage_error "$set_usage" ;;
        esac
      done
      command -v python3 >/dev/null 2>&1 || die "python3 is required for the engine's App"
      [ ! -t 0 ] || die "the App's private key is read from stdin: crew engine set $app_id < private-key.pem"
      engine_py set "$app_id" ${pins[@]+"${pins[@]}"} || exit 1 ;;
    remove)
      [ "$#" -eq 1 ] || usage_error "usage: crew engine remove"
      engine_py remove || exit 1 ;;
    *) usage_error "unknown argument '$verb' (usage: $(synopsis_of engine))" ;;
  esac
}

cmd_tick() {
  local dry=0 admit="" evict="" restage="" hold="" sleepbox=""
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --dry-run) dry=1; shift ;;
      # The host pass's own hands (#935, #936), inside its lock: never typed.
      --admit|--evict)
        [ "${CREW_SCHED_INTERNAL:-}" = 1 ] || usage_error "$1 is the host scheduler's, not a command (usage: $(synopsis_of tick))"
        need_value "$@"; if [ "$1" = --admit ]; then admit="$2"; else evict="$2"; fi; shift 2 ;;
      # The mechanic's remedies, run by the host (#942): never typed.
      --restage)
        [ "${CREW_SCHED_INTERNAL:-}" = 1 ] || usage_error "--restage is the host's, not a command"
        need_value "$@"; restage="$2"; shift 2 ;;
      --hold)
        [ "${CREW_SCHED_INTERNAL:-}" = 1 ] || usage_error "--hold is the host's, not a command"
        [ "$#" -ge 4 ] || usage_error "--hold BOX LANE EPOCH"; hold="$2 $3 $4"; shift 4 ;;
      # Deep sleep (#993): the disk guard's hand, run in the member's fleet.
      --sleep)
        [ "${CREW_SCHED_INTERNAL:-}" = 1 ] || usage_error "--sleep is the host's, not a command"
        [ "$#" -ge 4 ] || usage_error "--sleep BOX WHY IDLE_S"; sleepbox="$2 $3 $4"; shift 4 ;;
      *) usage_error "unknown argument '$1' (usage: $(synopsis_of tick))" ;;
    esac
  done
  if [ -n "$restage" ]; then need_box; tick_restage "$restage" && echo "  $restage: re-staged"; return $?; fi
  if [ -n "$sleepbox" ]; then
    need_box
    command -v python3 >/dev/null 2>&1 || die "python3 is required for deep sleep (the store)"
    # shellcheck disable=SC2086  # three words: BOX WHY IDLE_S
    tick_sleep $sleepbox
    return $?
  fi
  if [ -n "$hold" ]; then
    need_box
    local hb hl he
    read -r hb hl he <<<"$hold"
    # The lane's breaker state (breaker.sh's eight fields), tripped until HE:
    # the gate skips it, the probe never asked, until then (#939's hold).
    bxn "$hb" "mkdir -p ~/duty && printf '1\ttripped\thost-hold\tno\t0\t0\t%s\n' '$he' > ~/duty/.session-terminal.$hl" \
      && echo "  $hb: $hl held until $(date -u -d "@$he" +%Y-%m-%dT%H:%MZ)"
    return $?
  fi
  if [ -n "$admit" ] || [ -n "$evict" ]; then
    need_box
    command -v python3 >/dev/null 2>&1 || die "python3 is required for 'crew tick' (the store)"
    if [ -n "$admit" ]; then tick_admit "$admit"; else tick_evict "$evict"; fi
    return $?
  fi
  need_box
  [ -f "$ROSTER" ] || die "no roster at $ROSTER"
  require_operator_config "crew tick"
  command -v python3 >/dev/null 2>&1 || die "python3 is required for 'crew tick' (the store)"
  host_job tick tick_run "$dry"
}

# crew maintain — the boards the engine keeps (#985), on their own unit
# (crew-maintain.timer), never inside the tick: waking never waits on GitHub,
# and the step holds no host lock. Every scheduled fleet's repositories, or
# the named fleet's alone. Its failures are said, never the unit's.
cmd_maintain() {
  local dry=0
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --dry-run) dry=1; shift ;;
      *) usage_error "unknown argument '$1' (usage: $(synopsis_of maintain))" ;;
    esac
  done
  command -v python3 >/dev/null 2>&1 || die "python3 is required for 'crew maintain'"
  if [ -n "$FLEET_ID" ] || [ -n "$CONFIG_DIR_GIVEN" ]; then
    tick_maintain_logged "$dry" < <(echo "@fleet $(this_fleet_id)"; production_registry)
  else
    tick_maintain_logged "$dry" < <(fleet_walk_registries)
  fi
}

# The last command is the status source returns, under set -e (#1058).
:
