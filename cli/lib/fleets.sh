# cli/lib/fleets.sh — fleets: crew floor, init and profiles, the walk over
# every fleet, the repository gate and hold, box rm, fleet rm and
# migrate-repo, crew mirror.
# Sourced by cli/crew; no module runs on its own (#1058).
# shellcheck shell=bash


# crew floor — serve the fleet-floor console from THIS host, on IP:PORT.
#
# The floor reads every box over `box exec` and fires operator actions the same
# way (#38/#39). That is the whole point: the boxes have no inbound network
# path, but the host they run on has always had a control channel into them —
# the one `crew status` and `crew hire` already use. Nothing is installed in a
# box and no box has to reach out.
#
# It binds 0.0.0.0 by default because being reachable at IP:PORT is the job, so
# HTTP Basic auth is NOT optional: a page that can power-cycle boxes and start
# model sessions is not a page to leave open on a LAN. Without --pass or
# CREW_FLOOR_PASS one is generated and printed here, once.
cmd_floor() {
  need_box
  local port="${CREW_FLOOR_PORT:-8420}" bind="${CREW_FLOOR_BIND:-0.0.0.0}"
  local user="${CREW_FLOOR_USER:-operator}" pass="${CREW_FLOOR_PASS:-}"
  local interval="${CREW_FLOOR_INTERVAL:-60}" gen=0
  local roster="${CREW_FLOOR_ROSTER:-$ROSTER}"
  while [ $# -gt 0 ]; do
    case "$1" in
      --port)     need_value "$@"; port="$2";     shift 2 ;;
      --bind)     need_value "$@"; bind="$2";     shift 2 ;;
      --user)     need_value "$@"; user="$2";     shift 2 ;;
      --pass)     need_value "$@"; pass="$2";     shift 2 ;;
      --interval) need_value "$@"; interval="$2"; shift 2 ;;
      --roster)   need_value "$@"; roster="$2";   shift 2 ;;
      --local)    bind=127.0.0.1; shift ;;
      -h|--help) show_help floor; return 0 ;;
      *) usage_error "crew floor: unknown option '$1'" ;;
    esac
  done

  # The console is the ninth verb of #216's rule (#244). It reads like an
  # inspection surface and is not one: every button on the page fires through
  # POST /api/command, where `resume` uncomments a box's crontab and `message`
  # starts a real vendor-CLI session — the two acts #216 exists to stop the
  # fallback from performing. `do_command` gates only on the box being in the
  # resolved roster, and under the fallback the resolved roster is the shipped
  # one. Serving it is itself an act besides: a long-lived HTTP service on
  # 0.0.0.0 with a generated password is not the same category as printing a
  # table, and the browser gets none of the banner `crew status` prints.
  #
  # Placed after the option loop so `crew floor --port` still earns its
  # invocation-fault 2, and before the python3 / index.html / roster
  # preconditions so an unconfigured host gets the config answer rather than a
  # missing-build one. `--roster` does not lift it: that flag selects a roster
  # file while fleet.conf and the agent profiles still come from the resolved
  # config dir, so serving a console over a definition that is not the
  # resolved one is CREW_CONFIG_DIR's job.
  # #831: a host with no fleet yet serves the floor all the same: the world
  # opens in its builder (#932), the way a crew server starts.
  local empty=0
  if no_fleet_yet; then empty=1; else require_operator_config "crew floor"; fi

  command -v python3 >/dev/null \
    || die "python3 is required for 'crew floor' (stdlib only, nothing to install)"
  [ -f "$CREW_ROOT/fleet-floor/index.html" ] \
    || die "fleet-floor/index.html is missing — build it with fleet-floor/build.sh in a repository checkout, or reinstall (an installed tree carries the built page, not the builder)"
  # Named at startup rather than surfaced as an empty fleet on first poll: a
  # typo'd --roster otherwise renders a console with nothing on it, which reads
  # exactly like a dead host.
  [ "$empty" -eq 1 ] || [ -f "$roster" ] || die "no roster at '$roster' (--roster / CREW_FLOOR_ROSTER)"

  # Operator logins (#923): with one in the file, the floor answers to those
  # and no shared password is generated or printed.
  local nlogins
  nlogins="$(operators_names | grep -c . || true)"
  if [ -z "$pass" ] && [ "$nlogins" -eq 0 ]; then
    pass="$(head -c 18 /dev/urandom | base64 | tr -d '/+=' | cut -c1-20)"
    gen=1
  fi

  # The address an operator actually types. A host with several NICs gets them
  # all rather than a guess.
  local ips
  ips="$(hostname -I 2>/dev/null | tr ' ' '\n' | grep -E '^[0-9]' || true)"
  [ -z "$ips" ] && ips="127.0.0.1"

  echo "crew floor — fleet console"
  if [ "$bind" = "127.0.0.1" ]; then
    echo "  url       http://127.0.0.1:$port/   (loopback only)"
  else
    while read -r ip; do [ -n "$ip" ] && echo "  url       http://$ip:$port/"; done <<<"$ips"
  fi
  if [ "$nlogins" -gt 0 ]; then
    echo "  logins    $nlogins operator login(s): $(operators_names | paste -sd' ' - | sed 's/ /, /g') — each signs in as themselves (crew operator list)"
  else
    echo "  user      $user"
    if [ "$gen" -eq 1 ]; then
      echo "  password  $pass   (generated — pass --pass or CREW_FLOOR_PASS to fix it)"
    else
      echo "  password  (from --pass/CREW_FLOOR_PASS)"
    fi
    echo "  logins    none: one shared login. Give each person their own: crew operator add <name>"
  fi
  if [ "$empty" -eq 1 ]; then
    echo "  fleets    none yet — the world opens in its builder: place the Planner HQ, then a room per fleet"
  else
    echo "  polling   every ${interval}s over 'box exec' — nothing runs inside the boxes"
    # Always printed, not only when overridden: which boxes the console is
    # watching is the first thing to check when it shows something surprising.
    echo "  roster    $roster"
    # The host's other fleets (#814), each at /f/<id>/ behind this one port.
    local fleet_ids
    fleet_ids="$(fleet_dirs | awk -F '\t' -v d="$CONFIG_DIR" '$2 != d {printf "%s%s", sep, $1; sep=", "}')"
    [ -z "$fleet_ids" ] || echo "  fleets    $(this_fleet_id) and $fleet_ids — one world at /, a building each (the phone app at /phone/)"
  fi
  [ "$bind" = "127.0.0.1" ] \
    || echo "  NOTE      plain HTTP: the password crosses the network in the clear."
  echo

  if [ "$empty" -eq 1 ]; then
    CREW_FLOOR_PORT="$port" CREW_FLOOR_BIND="$bind" CREW_FLOOR_USER="$user" \
    CREW_FLOOR_PASS="$pass" CREW_FLOOR_INTERVAL="$interval" \
    CREW_FLOOR_VERSION="$(version)" CREW_FLEETS_DIR="$(fleets_dir)" CREW_FLOOR_EMPTY=1 \
      exec python3 "$CREW_ROOT/fleet-floor/server/floor.py"
  fi
  CREW_FLOOR_PORT="$port" CREW_FLOOR_BIND="$bind" CREW_FLOOR_USER="$user" \
  CREW_FLOOR_PASS="$pass" CREW_FLOOR_INTERVAL="$interval" \
  CREW_FLOOR_ROSTER="$roster" CREW_FLOOR_VERSION="$(version)" \
  CREW_FLEETS_DIR="$(fleets_dir)" \
    exec python3 "$CREW_ROOT/fleet-floor/server/floor.py"
}

cmd_init() {
  local target="" repo="" file name _agent _role _from
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --repo) need_value "$@"
              [ -z "$repo" ] || usage_error "one fleet, one repository (#1014): --repo is given once — make a new fleet for $2 (crew init --fleet <id> --repo $2)"
              repo="$2"; shift 2 ;;
      -*) usage_error "unknown argument '$1' (usage: crew init [config-dir] | crew init --fleet <id> [--repo <owner/repo>])" ;;
      *) [ -z "$target" ] || usage_error "usage: crew init [config-dir] | crew init --fleet <id> [--repo <owner/repo>]"
         target="$1"; shift ;;
    esac
  done
  if [ -n "$FLEET_INIT_ID" ]; then
    [ -z "$target" ] || usage_error "crew init --fleet <id> takes no directory: the fleet lives in $(fleets_dir)/<id>"
    if [ -n "$repo" ]; then
      fleet_repo_valid "$repo" || usage_error "--repo is owner/repo, not '$repo'"
    fi
    init_fleet "$FLEET_INIT_ID" "$repo"
    return 0
  fi
  [ -z "$repo" ] || usage_error "--repo goes with --fleet <id>: a fleet in the index, for one repository"
  # The plain form scaffolds a definition at a directory you name — a fixture,
  # a drill's own fleet. A fleet the service runs is `init --fleet <id>` (#822).
  [ -n "$target" ] ||
    usage_error "crew init needs a directory (crew init <dir>), or makes a fleet with: crew init --fleet <id>"
  [ ! -e "$target" ] ||
    die "refusing to overwrite existing operator config '$target'"

  mkdir -p "$target/agents"
  for file in fleet.roster fleet.conf notify-repos.txt doctrine.conf; do
    cp "$CREW_ROOT/examples/$file" "$target/$file"
  done

  echo "initialized operator config: $target"
  echo "edit the generated files, then run: CREW_CONFIG_DIR='$target' crew up"
  echo
  echo "static login obligations from fleet.roster (definition only; not a live auth check):"
  while read -r name _agent _role _from; do
    echo "  $name — crew login $name gh, then once hired crew login $name agent (or the floor's Credentials)"
  done < <(grep -vE '^[[:space:]]*(#|$)' "$target/fleet.roster")
}

# init_fleet ID — a new, EMPTY fleet in the index (#814). Unlike the plain
# `crew init`, whose roster is the shipped seven-box example to read and edit,
# a fleet made here (by hand or by the floor's "New fleet") starts with no
# member at all: its roster keeps the example's header and nothing below it,
# and it works no repository until one is named (--repo, or FLEET_REPO in its
# fleet.conf, #1014). Nothing can be created or armed from it until somebody
# adds a member.
init_fleet() { # ID [REPO]
  local id="$1" target file
  target="$(fleets_dir)/$id"
  [ ! -e "$target" ] || die "refusing to overwrite existing fleet '$id' at $target"
  mkdir -p "$target/agents"
  awk '/^[[:space:]]*#/ || /^[[:space:]]*$/ {print; next} {exit}' \
    "$CREW_ROOT/examples/fleet.roster" >"$target/fleet.roster"
  for file in fleet.conf notify-repos.txt doctrine.conf; do
    cp "$CREW_ROOT/examples/$file" "$target/$file"
  done
  if [ -n "${2:-}" ]; then
    # One fleet, one repository (#932, #1014): FLEET_REPO names it.
    fleet_repo_write "$target" "$2" "$id works one repository: its issues and pull requests are its board"
    echo "fleet '$id' works $2"
  fi
  echo "initialized fleet '$id': $target (no members yet)"
  echo "add members (the floor's Roster, or edit fleet.roster), then: crew --fleet $id up --dry-run"
}

cmd_profiles() {
  max_args profiles 0 "$@"
  fallback_banner
  local f name
  echo "roles:"
  for f in "$ROLES_DIR"/*.conf; do
    echo "  $(basename "$f" .conf) — $(sed -n '1s/^# *//p' "$f")"
  done
  echo "agents:"
  # The union of shipped and operator names, each resolved through agent_conf
  # so the line shown describes the file that will actually run; a profile the
  # operator supplied (or overrode) says so, because "listed here" must mean
  # "hireable" and an operator debugging a clash needs to see who won (#75).
  for name in $(agent_names | sort -u); do
    f="$(agent_conf "$name")"
    case "$f" in
      "$AGENTS_DIR"/*) echo "  $name — $(sed -n '1s/^# *//p' "$f")" ;;
      *)               echo "  $name — $(sed -n '1s/^# *//p' "$f")  [operator]" ;;
    esac
  done
}

# --- the host schedule over every fleet (#814) ---------------------------------
#
# The three scheduled verbs — `crew tick`, `crew restart --all`, `crew reset
# --all` — are one crontab line each, and a host with several fleets keeps
# those three lines: run with no fleet selected (no --fleet, CREW_FLEET or
# CREW_CONFIG_DIR) on a host whose index holds a fleet, each walks every fleet
# definition on the host in turn, each fleet against its own roster and store,
# each run taking the host maintenance lock itself. A fleet whose fleet.conf
# says HOST_SCHEDULE=off is named and skipped: the walk never reaches it, and
# only an explicit --fleet does. --all still means ONE fleet's roster.
fleet_walk_applies() { # VERB ARGS...
  local verb="$1" a all=0; shift
  [ -z "${CREW_FLEET_WALK:-}" ] || return 1
  [ -z "$FLEET_ID" ] && [ -z "$CONFIG_DIR_GIVEN" ] || return 1
  for a in "$@"; do
    case "$a" in --all) all=1 ;; --dry-run) : ;; --help|-h) return 1 ;; esac
  done
  case "$verb" in
    tick) : ;;
    restart|reset) [ "$all" -eq 1 ] || return 1 ;;
    *) return 1 ;;
  esac
  # #831: on a host with no fleet yet the schedule still runs, and walks none.
  [ -n "$(fleet_dirs)" ] || no_fleet_yet
}
fleet_walk() { # VERB ARGS...
  local verb="$1" id dir rc worst="" n=0 run="" a dry=0; shift
  # The tick's walk is two passes (#935): every fleet writes its candidates to
  # one run, then the host ranks them all together and starts what fits.
  if [ "$verb" = tick ] && [ -n "$(fleet_dirs)" ]; then
    run="$(sched_run_new)" || die "cannot create the host scheduler's run under $(sched_dir)"
    for a in "$@"; do [ "$a" != --dry-run ] || dry=1; done
  fi
  while IFS=$'\t' read -r id dir; do
    n=$((n + 1))
    if grep -qE '^[[:space:]]*HOST_SCHEDULE=["'"'"']?off' "$dir/fleet.conf" 2>/dev/null; then
      echo "== fleet $id: off the host schedule (HOST_SCHEDULE=off in $dir/fleet.conf) — not walked"
      continue
    fi
    echo "== fleet $id ($dir)"
    rc=0
    CREW_SCHED_RUN="$run" CREW_FLEET_WALK=1 CREW_CONFIG_DIR="$dir" "$CREW_ROOT/cli/crew" "$verb" "$@" </dev/null || rc=$?
    # The walk's status is the worst of the fleets': a box that failed (1)
    # outranks one skipped busy (3), which outranks "nothing to do" (4); a
    # fleet with nothing to do never hides one that acted (0).
    case "$rc:$worst" in
      0:|0:"$EXIT_NOTHING_TO_DO") worst=0 ;;
      0:*) : ;;
      "$EXIT_NOTHING_TO_DO":) worst="$EXIT_NOTHING_TO_DO" ;;
      "$EXIT_NOTHING_TO_DO":*) : ;;
      "$EXIT_SKIPPED_BUSY":|"$EXIT_SKIPPED_BUSY":0|"$EXIT_SKIPPED_BUSY":"$EXIT_NOTHING_TO_DO") worst="$EXIT_SKIPPED_BUSY" ;;
      "$EXIT_SKIPPED_BUSY":*) : ;;
      *) worst="$rc" ;;
    esac
  done < <(fleet_dirs)
  if [ -n "$run" ]; then
    echo "== host"
    rc=0
    host_job tick-host sched_then_sentinel "$run" "$dry" || rc=$?
    rm -rf -- "$run"
    case "$rc" in 0) worst=0 ;; "$EXIT_NOTHING_TO_DO") : ;; *) worst="$rc" ;; esac
  fi
  if [ "$n" -eq 0 ]; then
    # A crew server starts with no fleets (#831): the timers fire anyway, and
    # "nothing to do" is what they report, not a unit failure.
    no_fleet_yet || die "$verb: no fleet definition on this host"
    echo "$verb: no fleet on this host yet — nothing to walk (the floor's New fleet makes the first)"
    return "$EXIT_NOTHING_TO_DO"
  fi
  return "${worst:-$EXIT_NOTHING_TO_DO}"
}

# --- Fleet World's verbs (#932) ------------------------------------------------
#
# One fleet, one repository; one role per member: the world draws a project
# fleet as one building for one repository, and a member as the droid of its
# one role. Both rules hold for the host's PROJECT fleets — the index's
# fleets that are not a host chair; a CREW_CONFIG_DIR outside the index (a
# developer's or a suite's fixture) is not a fleet the world draws. New lines
# that break them are refused; a legacy fleet that already does is reported
# by `crew status` and `crew up`, and keeps working.
project_fleet() {
  local id
  id="$(this_fleet_id)"
  case "$id" in /*|planner|sentinel|mechanic|'') return 1 ;; esac
  return 0
}
# one_role_check ROLES VERB — refuse a new member with several roles.
one_role_check() {
  case "$1" in
    *,*) if project_fleet; then
           usage_error "$2: one role per member (--role $1) — a project fleet's member is one of triage, builder or reviewer"
         fi ;;
  esac
  return 0
}
# fleet_rules_report — the legacy lines and registries #932's rules name, as
# warnings: what to fix, never a refusal.
fleet_rules_report() {
  local name _agent roles problem
  problem="$(fleet_repo_problem "$CONFIG_DIR" "$FLEET_CONF")"
  if [ -n "$problem" ]; then
    echo "warning: $problem"
  elif [ "$CONFIG_IS_OPERATOR" -eq 1 ] && [ -z "$(fleet_repo)" ]; then
    echo "warning: this fleet names no repository (FLEET_REPO in $FLEET_CONF) — one fleet, one repository (#1014)"
  fi
  project_fleet || return 0
  while read -r name _agent roles _rest; do
    case "$roles" in *,*)
      echo "warning: $name names several roles ($roles) — one role per member: give it one, or split it into two members" ;;
    esac
  done < <(read_roster)
}

# fleet_repo_gate VERB ARGS... — refuse a verb that starts, stages or arms
# work while this fleet's repository is not settled (#1014, operator
# 2026-12-12): a fleet still listing several repositories in repos.txt does
# not run until it is split, and one still naming a single one there runs once
# it is migrated. Verbs that only read, take a fleet down or migrate it are
# not gated, nor a dry run (it reports the problem instead), nor the host's
# protective hands — the disk guard's sleep, the memory eviction and the
# mechanic's hold (internal, CREW_SCHED_INTERNAL only): a refused fleet must
# stay under the host's control. A refused TICK does not leave the fleet
# working unsupervised either: fleet_repo_hold stops its members.
fleet_repo_gate() { # VERB ARGS...
  local verb="$1" problem a
  shift
  case "$verb" in
    new|create-all|hire|hire-all|up|restart|resize|reset|tick|start|resume|upgrade|maintain|gold) ;;
    # crew disk's one start, restore-superseded, wakes a member (its reads
    # and the floor's disk gate stay open to an unsettled fleet).
    disk) [ "${1:-}" = restore-superseded ] || return 0 ;;
    *) return 0 ;;
  esac
  for a in "$@"; do [ "$a" != --dry-run ] || return 0; done
  # `crew maintain` with no fleet named walks every fleet (the crew-maintain
  # unit): the walk skips, and names, each fleet not settled; gating it on
  # whichever fleet resolved first would silence maintenance host-wide.
  if [ "$verb" = maintain ] && [ -z "$FLEET_ID" ] && [ -z "$CONFIG_DIR_GIVEN" ]; then return 0; fi
  if [ "$verb" = tick ] && [ "${CREW_SCHED_INTERNAL:-}" = 1 ]; then
    case "${1:-}" in --sleep|--evict|--hold) return 0 ;; esac
  fi
  problem="$(fleet_repo_problem "$CONFIG_DIR" "$FLEET_CONF")"
  # The lift and the hold touch boxes, so each runs under the host
  # maintenance lock (#1028 r10 F1): the lift inside the tick's own host_job
  # (tick_run), the hold in one of its own. A lock held elsewhere skips them
  # with the tick, and "no box was touched" stays true.
  if [ -z "$problem" ]; then
    # shellcheck disable=SC2034  # read in cli/lib/tick-run.sh
    [ "$verb" != tick ] || [ -n "${CREW_SCHED_INTERNAL:-}" ] || FLEET_REPO_LIFT_DUE=1
    return 0
  fi
  if [ "$verb" = tick ] && [ -z "${CREW_SCHED_INTERNAL:-}" ]; then
    host_job tick fleet_repo_hold "$problem" >&2 || true
  fi
  die "$verb refuses: $problem"
}

# THE HOST'S HOLD ON A REFUSED FLEET (#1028 review H1). A fleet whose tick is
# refused still has boxes up, each with its own cron and its old work
# registry: refusing alone would leave them working every repository the fleet
# listed, with nothing watching. So the refused tick stops each running member
# gracefully — `crew stop`'s own path: its crontab commented at once, so it
# claims nothing new, and drained and stopped once the run it is in ends (a
# later tick finishes what an earlier one began). The intent it writes names
# the host as the actor (FLEET_REPO_HOLD_ACTOR), and only those are lifted,
# by fleet_repo_hold_lift, once the fleet is settled: an operator's own stop
# is never lifted. One alert per problem, through the sentinel's channel, never
# a tick's worth of repeats; another when it clears.
FLEET_REPO_HOLD_ACTOR='host(#1014)'
fleet_repo_hold_stamp() {
  printf '%s/fleet-repo-held/%s' "$HOST_STATE_DIR" "$(printf '%s' "$CONFIG_DIR" | cksum | cut -d' ' -f1)"
}
fleet_repo_hold() { # PROBLEM
  local name _rest st intent actor id stamp pstate
  id="$(this_fleet_id)"
  echo "fleet $id is held: its members are stopped until its repository is settled — $1" >&2
  while read -r name _rest; do
    [ -n "$name" ] || continue
    st="$(box_state "$name")"; intent="$(intent_of "$name")"
    case "$intent:$st" in
      on-duty:running|on-duty:frozen)
        CREW_ACTOR="$FLEET_REPO_HOLD_ACTOR" cmd_stop "$name" >&2 || true ;;
      stopped:running)
        # A stop under way, the host's or the operator's: the tick that would
        # finish it is the one refused, so it is finished here, as its own.
        actor="$(intent_line "$name" | awk '{print $3}')"
        CREW_ACTOR="${actor:-$FLEET_REPO_HOLD_ACTOR}" cmd_stop "$name" >&2 || true ;;
      off-duty:running)
        # An unhire under way is protective too: finished once idle, as the
        # tick it stands in for would.
        read -r pstate _ <<<"$(drain_probe "$name")"
        if [ "$pstate" = idle ]; then unhire_finish "$name" >&2 || true
        else echo "  $name: off duty — finishing the run it is in ($pstate); stopped once it is idle" >&2; fi ;;
      on-duty:*) : ;;
      *) echo "  $name: $intent by the operator — left as it is" >&2 ;;
    esac
  done < <(read_roster)
  stamp="$(fleet_repo_hold_stamp)"
  [ "$(cat "$stamp" 2>/dev/null)" != "$id	$1" ] || return 0
  mkdir -p "${stamp%/*}" && printf '%s\t%s\n' "$id" "$1" >"$stamp"
  echo "ALERT: fleet $id is held, its members stopped — $1" >&2
  sentinel_alert "$id" "⚠️ $(hostname): fleet $id is held, its members stopped — $1"
}
# fleet_repo_hold_lift — the fleet is settled: the members the HOST stopped are
# on duty again (the tick wakes them when their board has work), and the
# alert clears. Run by a tick that passes the gate and by migrate-repo.
# fleet_repo_hold_lift [all] — the host's hold let go, each member it held
# re-staged first (#1014); `all` (the migration): every running member on
# duty too, re-staged now rather than at its next wake.
fleet_repo_hold_lift() { # [all]
  local all="${1:-}" name _rest stamp id lifted="" kept="" running held out rc reason pstate
  stamp="$(fleet_repo_hold_stamp)"
  while read -r name _rest; do
    [ -n "$name" ] || continue
    held=0
    if [ "$(intent_of "$name")" = stopped ] && [ "$(intent_line "$name" | awk '{print $3}')" = "$FLEET_REPO_HOLD_ACTOR" ]; then held=1; fi
    # Every member the hold lets go owes a re-stage, written BEFORE its hold
    # is cleared; a migrated fleet's every member owes one already.
    [ "$held" -eq 0 ] || restage_owed "$name" || restage_owed_set "$name" owed
    # A debt is derived (and marked, for the floor) only for one on duty or
    # held by the host (#1028 r10 F5): one the operator holds — stopped,
    # paused, off duty — is asked at its own start, which gates.
    [ "$held" -eq 1 ] || [ "$(intent_of "$name")" = on-duty ] || continue
    restage_owed "$name" || continue
    # A member the operator holds (stopped, paused, off duty) is theirs: its
    # start makes the re-stage, when they start it. One on duty is re-staged
    # here only by the migration; after it, by the gate at its next wake.
    running=0; [ "$(box_state "$name")" != running ] || running=1
    if [ "$held" -eq 0 ] && [ -z "$all" ]; then
      # On duty and up, owing a re-stage (#1028 r9 1): no run starts on its
      # old staging — its crontab commented — and once its run ends it is
      # re-staged in place, through the gate, which makes the crontab live
      # again (a failure is the gate's: counted, backed off, or held).
      if [ "$running" -eq 1 ] && [ "$(intent_of "$name")" = on-duty ]; then
        bxn "$name" "$(host_pause_sh)" >/dev/null 2>&1 || true
        read -r pstate _ <<<"$(drain_probe "$name")"
        restage_unreadable_note "$name" "$pstate"
        if [ "$pstate" != idle ]; then
          echo "  $name: owes a re-stage — its crontab commented; re-staged once the run it is in ends"
          kept="$kept $name"
        elif restage_backoff "$name" >/dev/null; then
          kept="$kept $name"
        elif ! restage_lock_take "$name"; then
          echo "  $name: owes a re-stage — its duty lock could not be taken (a run may be starting); re-staged at a later tick"
          kept="$kept $name"
        else
          member_restage_gate "$name" || kept="$kept $name"
          restage_lock_drop
        fi
      fi
      continue
    fi
    [ "$held" -eq 1 ] || [ "$(intent_of "$name")" = on-duty ] || continue
    if [ "$running" -eq 1 ]; then
      # Up: re-staged now, strictly (a veto that LEFT UNCHANGED its
      # repos.txt, or a box with no registry-sync, fails), before its crontab
      # is live; one that fails is held, its run finished first, and the
      # next lift tries again.
      # Never under a duty that is running (#1028 r8 B): it is tried once the
      # run ends, by the next lift.
      read -r pstate _ <<<"$(drain_probe "$name")"
      restage_unreadable_note "$name" "$pstate"
      # Anything but idle, or a lock a run took first (#1028 r11), is treated
      # as a run going: nothing staged under it.
      if [ "$pstate" != idle ] || ! restage_lock_take "$name"; then
        # Its crontab commented now (#1028 r9 1), so the run it is in is its
        # last on the old staging: held, it is re-staged by the lift once it
        # ends; on duty, by its next wake's gate, or its admit's once the
        # tick stops it idle.
        bxn "$name" "$(host_pause_sh)" >/dev/null 2>&1 || true
        case "$pstate" in
          busy) echo "  $name: a duty is running — it finishes, its crontab commented; re-staged once it ends" ;;
          idle) echo "  $name: its duty lock could not be taken (a run may be starting) — its crontab commented; re-staged at a later tick" ;;
          *) echo "  $name: its duty lock could not be read — its crontab commented; not re-staged under a run that may be going" ;;
        esac
        kept="$kept $name"
        continue
      fi
      rc=0; out="$(tick_restage "$name" strict)" || rc=$?
      restage_lock_drop
      if [ "$rc" -eq 0 ]; then
        [ -z "$out" ] || printf '%s\n' "$out"
        restage_done "$name"
        if [ "$held" -eq 1 ]; then
          intent_clear "$name" || continue
          lifted="$lifted $name"
          local arc=0
          task_cron_arm "$name" >/dev/null || arc=$?
          if [ "$arc" -eq 0 ]; then
            if task_order_holds "$name"; then
              echo "  $name: re-staged; its crontab stays paused while the $ORDER_VERB of $ORDER_REF is under way (#1013)"
            else
              echo "  $name: re-staged, and its crontab is live again"
            fi
          elif [ "$arc" -eq 1 ]; then
            echo "  $name: re-staged, on duty again; its task orders could not be staged, so its crontab stays paused — the host tick stages them and makes it live (#1013)"
          else
            echo "  $name: on duty again, but its crontab could not be made live — crew start $name"
          fi
        else
          echo "  $name: re-staged with its fleet's repository"
        fi
        continue
      fi
      printf '%s\n' "$out"
      reason="$(printf '%s\n' "$out" | tail -1 | sed "s/^  $name: //")"
      if [ "$held" -eq 1 ]; then
        # A veto stays failed (rc 2, #1028 r8 B): held until the operator's
        # start; one that may pass is counted and tried again.
        if [ "$rc" -eq 2 ]; then restage_owed_set "$name" failed "$reason"
        else restage_owed_set "$name" owed "$reason" "$(( $(restage_owed_fails "$name") + 1 ))" "$(date +%s)"; fi
        echo "  $name: still held — it could not be re-staged with the fleet's repository, so its crontab stays commented; $([ "$rc" -eq 2 ] && echo "crew start $name starts it as it is" || echo "the next tick tries again")"
      else
        restage_hold "$name" "$reason" "$rc"
      fi
      kept="$kept $name"
      continue
    fi
    # Down: its start makes the re-stage (member_restage_gate). One whose
    # last start could not is held until the operator starts it.
    [ "$held" -eq 1 ] || continue
    if restage_owed_failed "$name"; then
      echo "  $name: still held — its last start could not re-stage it with the fleet's repository ($(restage_owed_reason "$name")); crew start $name starts it as it is"
      kept="$kept $name"
      continue
    fi
    intent_clear "$name" || continue
    lifted="$lifted $name"
    echo "  $name: on duty again; its box is down, and is re-staged with the fleet's repository when it next starts"
  done < <(read_roster 2>/dev/null)
  [ -z "$lifted" ] || echo "  on duty again, the host's hold lifted:$lifted"
  # The hold stands, and its alert with it, while any member is still held —
  # or still owes its re-stage (#1028 F8).
  [ -z "$kept" ] || return 0
  [ -e "$stamp" ] || return 0
  while read -r name _rest; do
    [ -n "$name" ] || continue
    if [ "$(intent_of "$name")" = on-duty ]; then restage_owed "$name" && return 0
    else [ ! -f "$(restage_owed_file "$name")" ] || return 0; fi
  done < <(read_roster 2>/dev/null)
  id="$(this_fleet_id)"
  rm -f -- "$stamp"
  echo "  fleet $id: its repository is settled — the host's hold is lifted"
  sentinel_alert "$id" "✅ $(hostname): fleet $id: its repository is settled — the host's hold is lifted"
}

# registry_scope_leftovers DIR — the pre-#1014 per-member scope directories a
# definition still holds (repos.d/, notify-repos.d/), which nothing reads now.
registry_scope_leftovers() { # DIR
  local d out=""
  for d in repos.d notify-repos.d; do
    [ ! -d "$1/$d" ] || out="${out:+$out and }$d"
  done
  [ -z "$out" ] || printf '%s\n' "$out"
}

# fleet_repo_locked DIR CMD... — CMD under the fleet's .config.lock
# (fleetconf_with_lock: the one lock every writer of a fleet's definition
# takes, the floor's too), its descriptor closed for CMD: bash keeps its own
# copy close-on-exec while CMD runs, so the lock is held and no child CMD
# starts inherits it.
fleet_repo_locked() { # DIR CMD...
  fleetconf_with_lock "$1" fleet_repo_unheld "${@:2}"
}
fleet_repo_unheld() { # CMD...
  "$@" {FLEETCONF_LOCK_FD}<&-
}
# fleet_repo_write DIR REPO [NOTE] — set FLEET_REPO in DIR/fleet.conf, under
# its lock: every FLEET_REPO line (an `export` one too) above the managed
# block replaced by one, in the place of the first, every other line kept;
# when there is none, inserted (under NOTE) just above the managed block's
# mark, or at the end of a file without one. A FLEET_REPO inside the managed
# block is `crew config`'s to change: refused, nothing written. One
# validated key; REPO empty clears it.
fleet_repo_write() { # DIR REPO [NOTE]
  [ -z "$2" ] || fleet_repo_valid "$2" || die "FLEET_REPO is one owner/name repository, not '$2'"
  fleet_repo_locked "$1" fleet_repo_write_locked "$@" || die "cannot write $1/fleet.conf"
}
fleet_repo_write_locked() { # DIR REPO [NOTE]
  local conf="$1/fleet.conf" tmp rc=0
  # Beside the file a symlinked fleet.conf points to; installed there with its
  # mode, owner and group, fsynced (fleetconf_install).
  tmp="$(fleetconf_temp "$conf")" || return 1
  LC_ALL=C awk -v line="FLEET_REPO=$2" -v note="${3:-}" -v mark="$FLEETCONF_MARK" '
    function put() { if (note != "") print "# " note " (#1014)."; print line; done = 1 }
    mark != "" && $0 == mark && !below { if (!done) put(); below = 1; print; next }
    /^[ \t]*(export[ \t]+)?FLEET_REPO=/ {
      if (below) { managed = 1; exit 3 }
      if (!done) print line; done = 1; next
    }
    { print }
    END { if (managed) exit 3; if (!done) put() }' "$conf" >"$tmp" 2>/dev/null || rc=$?
  if [ "$rc" -ne 0 ]; then
    rm -f "$tmp"
    [ "$rc" -ne 3 ] || echo "crew: FLEET_REPO in $conf is set inside the managed block, which crew config keeps and does not set it in — edit fleet.conf by hand and move it above the marker; nothing written" >&2
    return 1
  fi
  fleetconf_install "$tmp" "$conf"
}

# confirm_typed WHAT NAME — a destructive verb's confirmation: --yes, or the
# name typed at a terminal. With neither, nothing happens.
confirm_typed() { # WHAT NAME
  if [ ! -t 0 ]; then
    usage_error "$1 deletes $2 and everything belonging to it: confirm by typing its name at a terminal, or pass --yes"
  fi
  local answer
  printf 'crew: %s deletes %s and everything belonging to it. Type %s to go on: ' "$1" "$2" "$2" >&2
  IFS= read -r answer || answer=""
  [ "$answer" = "$2" ] || die "not confirmed — nothing was deleted"
}

# floor_job_running FLEET|BOX — the floor's running job, when it is ANOTHER
# job than the one this process runs for (CREW_FLOOR_JOB_ID) and names it.
floor_job_running() { # KEY VALUE
  local rec="$HOST_STATE_DIR/floor-job.json" line
  [ -f "$rec" ] || return 1
  command -v jq >/dev/null 2>&1 || return 1
  line="$(jq -r --arg k "$1" --arg v "$2" --arg me "${CREW_FLOOR_JOB_ID:-}" '
    select(.state == "running" and .id != $me and (.[$k] // "") == $v)
    | "\(.floor_pid // "") crew \((.argv // []) | join(" "))"' "$rec" 2>/dev/null)" || return 1
  [ -n "$line" ] || return 1
  # A record whose floor is gone was left by a floor that died mid-job.
  case "${line%% *}" in ''|*[!0-9]*) ;; *) kill -0 "${line%% *}" 2>/dev/null || return 1 ;; esac
  echo "${line#* }"
}

# crew box rm <box> [--logout] [--yes] — discharge: the member's box and
# everything belonging to it deleted (#932, Q6). Unhired first if it is on
# duty (its claims go back to the board), stopped, deleted with its
# snapshots through box's own delete; then its roster line (journalled), its
# pool assignment and delivery records, its registry overrides, its intent
# and staging. The fleet's store keeps its sessions and spend as history.
cmd_box() {
  case "${1:-}" in
    rm) shift; box_rm "$@" ;;
    *) usage_error "usage: crew $(synopsis_of box)" ;;
  esac
}
box_rm() {
  local b="" yes=0 logout=0 other dir id
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --yes) yes=1; shift ;;
      --logout) logout=1; shift ;;
      -*) usage_error "unknown argument '$1' (usage: crew $(synopsis_of box))" ;;
      *) [ -z "$b" ] || usage_error "usage: crew $(synopsis_of box)"; b="$1"; shift ;;
    esac
  done
  [ -n "$b" ] || usage_error "usage: crew $(synopsis_of box)"
  need_box
  require_operator_config "crew box rm"
  # Which fleet's member it is: this one's, or another fleet's on the host —
  # run as that fleet then. Crew deletes only its own members' boxes.
  if ! roster_names | grep -xF -- "$b" >/dev/null; then
    other="$(fleet_claiming_box "$b")"
    if [ -n "$other" ]; then
      while IFS=$'\t' read -r id dir; do
        [ "$id" != "$other" ] || break
      done < <(fleet_dirs)
      local -a again=(box rm "$b")
      [ "$yes" -eq 0 ] || again+=(--yes)
      [ "$logout" -eq 0 ] || again+=(--logout)
      CREW_CONFIG_DIR="$dir" exec "$CREW_ROOT/cli/crew" "${again[@]}"
    fi
    die "box rm refuses $b: it is not on any fleet's roster on this host — crew deletes only its own members' boxes"
  fi
  local busy
  if busy="$(floor_job_running box "$b")"; then
    die "box rm refuses $b: the floor is running '$busy' on it"
  fi
  [ "$yes" -eq 1 ] || confirm_typed "crew box rm" "$b"
  local rc=0
  host_job box-rm box_rm_run "$b" "$logout" || rc=$?
  [ "$rc" -ne "$EXIT_NOTHING_TO_DO" ] || die "box rm: the host maintenance lock is held — nothing was deleted; try again when it is free"
  return "$rc"
}
box_rm_run() { # BOX LOGOUT
  local b="$1" logout="$2" st
  if box_exists "$b"; then
    if [ -f "$CONFIG_DIR/store/staged/$b.bench" ] && { [ "$(intent_of "$b")" != off-duty ] || intent_stopping "$b"; }; then
      echo "  $b: unhiring it first — its claims go back to the board"
      local -a uh=("$b")
      [ "$logout" -eq 0 ] || uh+=(--logout)
      ( cmd_unhire "${uh[@]}" ) || { echo "  $b: unhire FAILED — nothing was deleted"; return 1; }
      if intent_stopping "$b"; then
        echo "  $b: it is in a run — off duty now, and it hands back its claims when the run ends; run 'crew box rm $b' again then. Nothing was deleted."
        return 1
      fi
    fi
    st="$(box_state "$b")"
    case "$st" in
      running|frozen)
        if box down "$b" </dev/null >/dev/null 2>&1; then echo "  $b: stopped"
        else
          member_kill "$b" >/dev/null 2>&1 || { echo "  $b: it would not stop — nothing was deleted"; return 1; }
          echo "  $b: force-stopped"
        fi ;;
    esac
    if ! box rm --force "$b" </dev/null; then
      echo "  $b: box rm FAILED — the box is still there; its roster line and records are kept"
      return 1
    fi
    echo "  $b: box and its snapshots deleted"
  else
    echo "  $b: no box by that name — clearing what crew holds for it"
  fi
  box_rm_forget "$b"
}
# box_rm_roster_line BOX — the roster without BOX's line.
box_rm_roster_line() {
  local tmp
  tmp="$(fleetconf_temp "$ROSTER")" || return 1
  awk -v n="$1" '/^[[:space:]]*(#|$)/ {print; next} $1 == n {next} {print}' "$ROSTER" >"$tmp" || { rm -f "$tmp"; return 1; }
  fleetconf_install "$tmp" "$ROSTER"
}
# chair_roster_append ROSTER LINE — LINE at the end of ROSTER, written beside
# it and renamed over it; run under the fleet's .config.lock (#1015).
chair_roster_append() {
  local tmp
  tmp="$(fleetconf_temp "$1")" || return 1
  { cat "$1"; [ ! -s "$1" ] || [ "$(tail -c1 "$1" | od -An -c | tr -d ' ')" = '\n' ] || printf '\n'; printf '%s\n' "$2"; } >"$tmp" ||
    { rm -f "$tmp"; return 1; }
  fleetconf_install "$tmp" "$1"
}
# box_rm_forget BOX — everything crew holds for a member, but its history.
box_rm_forget() {
  local b="$1" f
  # Under the fleet's .config.lock, onto the roster's resolved path (#1015).
  fleetconf_with_lock "$CONFIG_DIR" box_rm_roster_line "$b" || { echo "  $b: $(fleetconf_failed $? "its roster line could not be removed")"; return 1; }
  printf '%s roster box-rm actor=cli:%s removed=%s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "${USER:-?}" "$b" \
    >>"$CONFIG_DIR/.roster-journal.log" 2>/dev/null || echo "  $b: NOTE — the roster journal could not be appended to"
  echo "  $b: its roster line removed"
  for f in "$CONFIG_DIR/store/staged/$b.bench" "$(pool_dir)/delivered/$b" "$(pool_dir)/verdicts/$b"; do
    rm -f -- "$f"
  done
  rm -f -- "$CONFIG_DIR/store/logout/$b".*
  mirror_box_reset "$b"
  # Its re-stage debt and the epoch it took (#1014): a new box of the name
  # starts from neither.
  restage_owed_clear "$b"
  restage_epoch_set "$b" ""
  intent_clear "$b"
  task_forget "$b"
  echo "  $b: its overrides, pool records, intent, task orders and staging cleared — its sessions and spend stay in the store"
}

# crew fleet rm <id> [--chair] [--yes] — demolish (#932, Q6): the fleet's
# directory deleted — its roster, fleet.conf, registries, store and journals.
# Refused while its roster names a member (discharge them first), for a host
# chair without --chair, for a chair while one built after it stands, and
# while the floor runs a job for it.
cmd_fleet() {
  case "${1:-}" in
    rm) shift; fleet_rm "$@" ;;
    migrate-repo) shift; fleet_migrate_repo "$@" ;;
    *) usage_error "usage: crew $(synopsis_of fleet)" ;;
  esac
}

# crew fleet migrate-repo [--keep <owner/name>] [--accept-widen] — the
# operator's step for #1014 (upgrade convergence is off, so nothing does it
# for them): the fleet's repos.txt becomes FLEET_REPO in its fleet.conf.
#   - One entry moves as it is; a fleet listing several is refused, naming
#     them, until --keep picks the one it keeps — the others are a fleet each,
#     made by hand.
#   - A FLEET_REPO already set wins: a repos.txt that agrees with it is put
#     aside; one that names anything else is refused until --keep names
#     FLEET_REPO, and what it drops is journalled.
#   - A member with its own scope (repos.d/<box>.txt, notify-repos.d/<box>.txt)
#     other than what the fleet now names — an empty one included — would be
#     widened to the fleet's: refused, naming the members, unless
#     --accept-widen (or split them into a fleet of their own first).
#   - repos.txt, repos.d/ and notify-repos.d/ are kept beside it with a
#     .pre-1014 suffix, never deleted.
# Everything is checked before anything is written; the writes are made under
# the fleet's .config.lock. With no fleet named on a host with fleets, every
# fleet is walked; --keep needs --fleet. Idempotent. The members the host
# stopped for this fleet (fleet_repo_hold) are on duty again after it.
fleet_migrate_repo() {
  local keep="" widen_ok=0 id dir rc=0
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --keep) need_value "$@"; keep="$2"; shift 2 ;;
      --accept-widen) widen_ok=1; shift ;;
      *) usage_error "unknown argument '$1' (usage: crew $(synopsis_of fleet))" ;;
    esac
  done
  [ -z "$keep" ] || fleet_repo_valid "$keep" || usage_error "--keep is one owner/name repository, not '$keep'"
  if [ -z "${CREW_FLEET_WALK:-}" ] && [ -z "$FLEET_ID" ] && [ -z "$CONFIG_DIR_GIVEN" ] && [ -n "$(fleet_dirs)" ]; then
    [ -z "$keep" ] || usage_error "--keep names the repository ONE fleet keeps: name it with --fleet <id>"
    while IFS=$'\t' read -r id dir; do
      echo "== fleet $id ($dir)"
      if [ "$widen_ok" -eq 1 ]; then
        CREW_FLEET_WALK=1 CREW_CONFIG_DIR="$dir" "$CREW_ROOT/cli/crew" fleet migrate-repo --accept-widen </dev/null || rc=1
      else
        CREW_FLEET_WALK=1 CREW_CONFIG_DIR="$dir" "$CREW_ROOT/cli/crew" fleet migrate-repo </dev/null || rc=1
      fi
    done < <(fleet_dirs)
    return "$rc"
  fi
  require_operator_config "crew fleet migrate-repo"
  # Checked before the lock, so a refusal is said at once; checked again
  # under it (fleet_migrate_apply), so nothing changed in between is written
  # over.
  fleet_migrate_plan "$keep" "$widen_ok"
  fleet_repo_locked "$CONFIG_DIR" fleet_migrate_apply "$keep" "$widen_ok" ||
    die "the migration of $CONFIG_DIR did not complete — see above"
  # Under the host maintenance lock (#1028 r10 F1); held elsewhere, the
  # next tick's lift does it.
  local lrc=0
  host_job migrate-repo fleet_repo_hold_lift all || lrc=$?
  [ "$lrc" -ne "$EXIT_NOTHING_TO_DO" ] || echo "the host maintenance lock is held — its members are re-staged, and the host's hold lifted, by the next tick"
  [ -z "$MIG_KEPT" ] || echo "the next staging (the tick's wake, crew upgrade) gives each member a work registry of that one repository"
}
# fleet_migrate_plan KEEP WIDEN_OK — every check of a migration, before any
# write: dies with the refusal, or sets MIG_RAW MIG_KEPT MIG_LEGACY
# MIG_DROPPED MIG_WIDEN MIG_MOVING for fleet_migrate_apply.
fleet_migrate_plan() { # KEEP WIDEN_OK
  local keep="$1" widen_ok="$2" legacy n raw kept dropped="" d f sel nsel nfleet widen="" moving=""
  ! fleet_repo_in_managed "$FLEET_CONF" || die "$(fleet_repo_problem "$CONFIG_DIR" "$FLEET_CONF")"
  legacy="$(fleet_legacy_entries "$CONFIG_DIR/repos.txt")"
  n=0; [ -z "$legacy" ] || n="$(wc -l <<<"$legacy" | tr -d ' ')"
  raw="$(fleet_repo_raw "$FLEET_CONF")"
  # 1. What the fleet keeps. Every refusal is made here, before any write.
  if [ -n "$raw" ]; then
    fleet_repo_valid "$raw" || die "FLEET_REPO=$raw in $FLEET_CONF is not one owner/name repository — correct it by hand"
    [ -z "$keep" ] || [ "$keep" = "$raw" ] ||
      die "this fleet already works $raw (FLEET_REPO in $FLEET_CONF) — change it there, not with --keep"
    kept="$raw"
    if [ "$n" -gt 0 ] && [ "$legacy" != "$raw" ]; then
      [ -n "$keep" ] || die "this fleet works $raw (FLEET_REPO in $FLEET_CONF), but its repos.txt names $(paste -sd' ' - <<<"$legacy")
  One fleet, one repository (#1014): repos.txt is put aside only when it agrees.
  Keep FLEET_REPO, dropping the rest: crew$(fleet_flag "$CONFIG_DIR") fleet migrate-repo --keep $raw
  and make a fleet for each repository it drops: crew init --fleet <id> --repo <owner/name>"
      dropped="$(grep -Fxv -- "$raw" <<<"$legacy" || true)"
    fi
  elif [ "$n" -eq 0 ]; then
    [ -z "$keep" ] || die "repos.txt names no repository to keep — set FLEET_REPO=$keep in $FLEET_CONF, or crew init a fleet for it"
    kept=""
  elif [ "$n" -eq 1 ] && { [ -z "$keep" ] || [ "$keep" = "$legacy" ]; }; then
    fleet_repo_valid "$legacy" || die "repos.txt names '$legacy', which is not one owner/name repository — set FLEET_REPO in $FLEET_CONF by hand"
    kept="$legacy"
  else
    [ -n "$keep" ] || die "this fleet works $n repositories in repos.txt: $(paste -sd' ' - <<<"$legacy")
  One fleet, one repository (#1014): it does not run until it is split.
  Keep one:   crew$(fleet_flag "$CONFIG_DIR") fleet migrate-repo --keep <owner/name>
  then make a fleet for each of the others, and move their members to it:
              crew init --fleet <id> --repo <owner/name>"
    grep -Fxq -- "$keep" <<<"$legacy" || die "$keep is not in repos.txt ($(paste -sd' ' - <<<"$legacy")) — --keep picks one of them"
    kept="$keep"
    dropped="$(grep -Fxv -- "$keep" <<<"$legacy")"
  fi
  # 2. No member widened unawares: a selection of its own other than what the
  # fleet names now (an empty one included) is said, by member.
  for f in "$CONFIG_DIR"/repos.d/*.txt; do
    [ -f "$f" ] || continue
    sel="$(fleet_legacy_entries "$f")"
    [ "$sel" = "$kept" ] || widen="$widen
    $(basename "$f" .txt): worked $(paste -sd' ' - <<<"${sel:-}" | sed 's/^$/nothing/') (repos.d) — would work ${kept:-nothing}"
  done
  nfleet="$(fleet_legacy_entries "$NOTIFY_REPOS_SEED" | sort -u)"
  for f in "$CONFIG_DIR"/notify-repos.d/*.txt; do
    [ -f "$f" ] || continue
    nsel="$(fleet_legacy_entries "$f" | sort -u)"
    [ "$nsel" = "$nfleet" ] || widen="$widen
    $(basename "$f" .txt): notified $(paste -sd' ' - <<<"${nsel:-}" | sed 's/^$/nothing/') (notify-repos.d) — would be notified $(paste -sd' ' - <<<"$nfleet" | sed 's/^$/nothing/')"
  done
  if [ -n "$widen" ] && [ "$widen_ok" -eq 0 ]; then
    die "these members have a scope of their own, which this migration would replace by the fleet's (#1014):$widen
  Split them into a fleet of their own first (crew init --fleet <id> --repo <owner/name>, and move them),
  or accept it: crew$(fleet_flag "$CONFIG_DIR") fleet migrate-repo${keep:+ --keep $keep} --accept-widen"
  fi
  # 3. Every target free before anything moves.
  for d in repos.txt repos.d notify-repos.d; do
    [ -e "$CONFIG_DIR/$d" ] || continue
    [ ! -e "$CONFIG_DIR/$d.pre-1014" ] || die "$CONFIG_DIR/$d.pre-1014 already exists — move $CONFIG_DIR/$d aside by hand; nothing was changed"
    moving="$moving $d"
  done
  MIG_RAW="$raw" MIG_KEPT="$kept" MIG_LEGACY="$legacy" MIG_DROPPED="$dropped" MIG_WIDEN="$widen" MIG_MOVING="$moving"
}
# fleet_migrate_apply KEEP WIDEN_OK — a migration's writes, under the fleet's
# lock, from a plan made again under it.
fleet_migrate_apply() { # KEEP WIDEN_OK
  local d
  fleet_migrate_plan "$1" "$2"
  if [ -n "$MIG_RAW" ]; then
    echo "FLEET_REPO=$MIG_RAW already — nothing to move"
  elif [ -z "$MIG_KEPT" ]; then
    echo "no repository in repos.txt — this fleet names none (set FLEET_REPO in $FLEET_CONF)"
  else
    fleet_repo_write_locked "$CONFIG_DIR" "$MIG_KEPT" "the fleet's one repository, moved from repos.txt" || return 1
    if [ -z "$MIG_DROPPED" ]; then echo "FLEET_REPO=$MIG_KEPT — moved from repos.txt"; else echo "FLEET_REPO=$MIG_KEPT — kept from repos.txt"; fi
  fi
  [ -z "$MIG_DROPPED" ] || echo "not this fleet's any more, each to a fleet of its own (crew init --fleet <id> --repo <owner/name>): $(paste -sd' ' - <<<"$MIG_DROPPED")"
  [ -z "$MIG_LEGACY" ] || [ -z "$MIG_KEPT" ] || migrate_repo_journal "$MIG_KEPT" "$MIG_DROPPED"
  if [ -n "$MIG_WIDEN" ]; then
    echo "widened to the fleet's scope (--accept-widen):$MIG_WIDEN"
    migrate_repo_widen_journal "$MIG_WIDEN"
  fi
  for d in $MIG_MOVING; do
    mv -- "$CONFIG_DIR/$d" "$CONFIG_DIR/$d.pre-1014" || return 1
    echo "kept $CONFIG_DIR/$d as $d.pre-1014 — it is no longer read"
  done
  # Every member owes a re-stage with the fleet's one repository, whatever
  # its state: nothing puts it on duty before it is made (member_restage_gate).
  # Only when something moved (#1028 r8 A): FLEET_REPO written, or repos.txt
  # or a scope set aside. A fleet already migrated is left as it is.
  # An epoch file that cannot be read is rewritten above every epoch the
  # fleet's records and checkpoints name (#1028 r9 2), even with nothing to
  # move: restores then read it again as on a migrated fleet.
  if [ "$(fleet_repo_epoch)" = corrupt ] && ! { [ -n "$MIG_KEPT" ] && { [ -z "$MIG_RAW" ] || [ -n "$MIG_MOVING" ]; }; }; then
    fleet_repo_epoch_bump || return 1
    echo "its repository epoch could not be read — rewritten as $(fleet_repo_epoch)"
  fi
  if [ -n "$MIG_KEPT" ] && { [ -z "$MIG_RAW" ] || [ -n "$MIG_MOVING" ]; }; then
    local name _rest n=0
    fleet_repo_epoch_bump || return 1
    while read -r name _rest; do
      [ -n "$name" ] || continue
      restage_owed "$name" || restage_owed_set "$name" owed
      n=$((n + 1))
    done < <(read_roster 2>/dev/null)
    [ "$n" -eq 0 ] || echo "each of its $n member(s) is re-staged with $MIG_KEPT before it goes on duty again"
  fi
}
# migrate_repo_journal KEPT DROPPED — one line in the registry journal the
# floor keeps (floor/registry.py), so the move is attributable like any other
# change to the fleet's repository.
migrate_repo_journal() { # KEPT DROPPED
  printf '%s registry migrate-repo file=fleet.conf box=- actor=cli:%s entries=%s added=%s removed=%s\n' \
    "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "${USER:-?}" "$1" "$1" "$(paste -sd, - <<<"$2" | sed 's/^$/-/')" \
    >>"$CONFIG_DIR/.registry-journal.log" 2>/dev/null || true
}
migrate_repo_widen_journal() { # WIDEN
  printf '%s registry migrate-repo:accept-widen file=fleet.conf box=- actor=cli:%s members=%s\n' \
    "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "${USER:-?}" "$(sed -n 's/^ *\([^:]*\):.*/\1/p' <<<"$1" | sort -u | paste -sd, -)" \
    >>"$CONFIG_DIR/.registry-journal.log" 2>/dev/null || true
}
fleet_rm() {
  local id="" chair=0 yes=0 dir later members busy
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --chair) chair=1; shift ;;
      --yes) yes=1; shift ;;
      -*) usage_error "unknown argument '$1' (usage: crew $(synopsis_of fleet))" ;;
      *) [ -z "$id" ] || usage_error "usage: crew $(synopsis_of fleet)"; id="$1"; shift ;;
    esac
  done
  valid_fleet_id "$id" || usage_error "usage: crew $(synopsis_of fleet)"
  dir="$(fleets_dir)/$id"
  [ -f "$dir/fleet.roster" ] || die "no fleet '$id' in $(fleets_dir)"
  case "$id" in
    planner|sentinel|mechanic)
      [ "$chair" -eq 1 ] || die "fleet rm refuses $id: it is a host chair — crew fleet rm $id --chair, if that is meant (no $id until a new one is trained)"
      case "$id" in planner) later="mechanic sentinel" ;; sentinel) later="mechanic" ;; *) later="" ;; esac
      for c in $later; do
        [ ! -f "$(fleets_dir)/$c/fleet.roster" ] || die "fleet rm refuses $id: the $c still stands — host chairs come down in reverse build order (crew fleet rm $c --chair first)"
      done ;;
    *) [ "$chair" -eq 0 ] || usage_error "--chair is for a host chair (planner, sentinel, mechanic), and $id is a project fleet" ;;
  esac
  members="$(roster_names_in "$dir" | paste -sd' ' -)"
  [ -z "$members" ] || die "fleet rm refuses $id: its roster still names $members — discharge them first (crew --fleet $id box rm <box>)"
  if busy="$(floor_job_running fleet "$id")"; then
    die "fleet rm refuses $id: the floor is running '$busy' for it"
  fi
  [ "$yes" -eq 1 ] || confirm_typed "crew fleet rm" "$id"
  local rc=0
  host_job fleet-rm fleet_rm_run "$id" "$dir" || rc=$?
  [ "$rc" -ne "$EXIT_NOTHING_TO_DO" ] || die "fleet rm: the host maintenance lock is held — nothing was deleted; try again when it is free"
  return "$rc"
}
fleet_rm_run() { # ID DIR
  rm -rf -- "$2" || { echo "fleet $1: $2 could not be deleted whole — what is left is listed by: ls $2"; return 1; }
  mirror_forget "$1"
  # The epoch records that name it (#1028 r9 2): members moved away left
  # theirs, and a fleet made again under the id starts from none.
  local f
  for f in "$HOST_STATE_DIR"/restage-epoch/*; do
    [ -f "$f" ] || continue
    case "$(head -1 "$f" 2>/dev/null)" in "$1":*) rm -f -- "$f" ;; esac
  done
  host_job_log "fleet $1 deleted by cli:${USER:-?}"
  echo "fleet $1: deleted ($2) — its building comes down from the world's layout"
}

# crew mirror — the host copy of the fleet's repository (#1024); the work is
# shared/lib/host/mirror.sh's. sync and feed act whether or not the tick
# would, so an operator can seed a member before turning the switch on.
cmd_mirror() {
  local sub="${1:-status}" repo rc=0
  [ "$#" -eq 0 ] || shift
  case "$sub" in
    status) max_args mirror 0 "$@"; mirror_status ;;
    sync)
      max_args mirror 0 "$@"
      while IFS= read -r repo; do
        [ -n "$repo" ] || continue
        if mirror_sync "$repo"; then echo "mirror: $repo fetched"; else rc=1; fi
      done < <(mirror_repos)
      return "$rc" ;;
    feed)
      local force=0
      [ "${1:-}" != --force ] || { force=1; shift; }
      [ "$#" -eq 1 ] || usage_error "usage: $(synopsis_of mirror)"
      grep -qxF -- "$1" <<<"$(roster_names)" || die "mirror feed: $1 is not on this fleet's roster"
      need_box
      while IFS= read -r repo; do
        [ -n "$repo" ] || continue
        MIRROR_FORCE="$force" mirror_feed "$1" "$repo" || rc=1
      done < <(mirror_repos)
      return "$rc" ;;
    *) usage_error "usage: $(synopsis_of mirror)" ;;
  esac
}

# The last command is the status source returns, under set -e (#1058).
:
