# cli/lib/roles.sh — the role services: crew planner, sentinel and mechanic,
# and crew queue.
# Sourced by cli/crew; no module runs on its own (#1058).
# shellcheck shell=bash


# crew planner — the host's planner (#938). `init` makes the reserved
# fleet `planner` (not a project fleet: no share, no fleet cap, the scheduler's
# reserved slot) with one member of the role `planner`, its own repository
# as its FLEET_REPO; every member mechanism then works for it as for any
# member (hire, credentials, the floor's Cell, Messages). With no argument it
# says where the planner stands.
cmd_planner() { chair_cmd planner "$@"; }

# chair_cmd CHAIR [init …] — the host's chairs (#938, #941, #942): the planner,
# the sentinel and the mechanic, each the one member of a reserved host-level
# fleet named after it, with the role of the same name and its own repository
# as its FLEET_REPO (heavy-duty/log by default: the chairs tell their
# records apart by label). `init` makes the fleet and the member; with no
# argument it says where the chair stands. Every member mechanism then works
# for it as for any member: up, hire, credentials and the pool, its Cell.
chair_cmd() {
  local chair="$1" sub="${2:-}" repo="heavy-duty/log" agent=claude name="$1" size=s login="" dir service=0 svcbox=crew-host
  shift
  dir="$(fleets_dir)/$chair"
  case "$sub" in
    ""|--json)
      [ "$chair" != sentinel ] || [ "$sub" != --json ] || { sentinel_py list --state "$HOST_STATE_DIR" --json; return 0; }
      if [ ! -f "$dir/fleet.roster" ]; then echo "$chair: none on this host — crew $chair init makes it"; else
        echo "$chair: fleet $chair ($dir)"
        echo "  home: $(fleet_repo_of "$dir")"
        echo "  member: $(awk '!/^[[:space:]]*(#|$)/ {print; exit}' "$dir/fleet.roster")"
      fi
      case "$chair" in
        planner)
          [ ! -f "$dir/fleet.roster" ] || echo "  reads beside it: $(CONFIG_DIR="$dir" planner_watch_repos | paste -sd' ' -)"
          if [ -f "$dir/fleet.roster" ] && [ -n "$(svc_box planner "$dir")" ]; then
            # The service (#1042): its records are the store's, not its repository's.
            echo "  daily plan at $(policy_value PLANNER_PLAN_HOUR):00 · its records are in the host store, not $(fleet_repo_of "$dir")"
            plans_py show --store "$(plannersvc_store)" 2>/dev/null | sed 's/^/  /'
          else
            echo "  autonomy: $(policy_value PLANNER_AUTONOMY) · daily plan at $(policy_value PLANNER_PLAN_HOUR):00 · trusted minters: $(policy_value TRUSTED_MINTERS)"
          fi
          [ ! -f "$dir/fleet.roster" ] || svc_status planner "$dir" | sed 's/^/  /' ;;
        sentinel) sentinel_py list --state "$HOST_STATE_DIR"; [ ! -f "$dir/fleet.roster" ] || svc_status sentinel "$dir" | sed 's/^/  /' ;;
        mechanic) echo "  autonomy: $(policy_value MECHANIC_AUTONOMY)"; [ ! -f "$dir/fleet.roster" ] || svc_status mechanic "$dir" | sed 's/^/  /' ;;
      esac
      return 0 ;;
    init) shift ;;
    request|autonomy)
      # The planner's records (#1042): an operator's request to it, and the
      # level of each class of its acts. In the planner fleet's store.
      [ "$chair" = planner ] || usage_error "unknown argument '$sub' (usage: $(synopsis_of "$chair"))"
      [ -f "$dir/fleet.roster" ] || die "the planner: none on this host — crew planner init makes it"
      command -v python3 >/dev/null 2>&1 || die "python3 is required for 'crew planner $sub'"
      local actor="${CREW_ACTOR:-${SUDO_USER:-${USER:-cli}}}"
      if [ "$sub" = request ]; then
        { [ "$#" -eq 2 ] && [ -n "$2" ]; } || usage_error "usage: crew planner request <text>"
        plans_py request --store "$(plannersvc_store)" --by "$actor" --text "$2"
        return
      fi
      case "$#" in
        1) plans_py autonomy --store "$(plannersvc_store)" ;;
        2) [ "$2" = --json ] || usage_error "usage: crew planner autonomy [--json | <class> propose|direct]"
           plans_py autonomy --store "$(plannersvc_store)" --json ;;
        3) plans_py autonomy --store "$(plannersvc_store)" --set "$2=$3" --by "$actor" ;;
        *) usage_error "usage: crew planner autonomy [--json | <class> propose|direct]" ;;
      esac
      return ;;
    service|retire)
      svc_is_role "$chair" || usage_error "unknown argument '$sub' (usage: $(synopsis_of "$chair"))"
      [ -f "$dir/fleet.roster" ] || die "the $chair: none on this host — crew $chair init makes it"
      case "$sub:${2:-}:${3:-}" in
        service::) svc_status "$chair" "$dir" ;;
        service:off:) svc_off "$chair" "$dir" ;;
        service:retry:) svc_retry "$chair" "$dir" ;;
        service:restart:) svc_restart "$chair" "$dir" ;;
        retire::)
          # Drained as the chair fleet's own member: its store, its door.
          if [ "$(cd "$CONFIG_DIR" 2>/dev/null && pwd -P)" != "$(cd "$dir" && pwd -P)" ]; then
            CREW_FLEET_WALK=1 CREW_CONFIG_DIR="$dir" exec "$CREW_ROOT/cli/crew" "$chair" retire
          fi
          svc_retire "$chair" "$dir" ;;
        *) usage_error "usage: $(synopsis_of "$chair")" ;;
      esac
      return ;;
    *) usage_error "unknown argument '$sub' (usage: $(synopsis_of "$chair"))" ;;
  esac
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --repo) need_value "$@"; repo="$2"; shift 2 ;;
      --agent) need_value "$@"; agent="$2"; shift 2 ;;
      --name) need_value "$@"; name="$2"; shift 2 ;;
      --size) need_value "$@"; size="$2"; shift 2 ;;
      --login) need_value "$@"; login="$2"; shift 2 ;;
      --service) svc_is_role "$chair" || usage_error "--service is for a chair that runs as a service ($SVC_ROLES) (usage: $(synopsis_of "$chair"))"; service=1; shift ;;
      --box) svc_is_role "$chair" || usage_error "--box is for a chair that runs as a service ($SVC_ROLES) (usage: $(synopsis_of "$chair"))"; need_value "$@"; svcbox="$2"; shift 2 ;;
      *) usage_error "unknown argument '$1' (usage: $(synopsis_of "$chair"))" ;;
    esac
  done
  fleet_repo_valid "$repo" || usage_error "--repo is owner/repo, not '$repo'"
  case "$size" in s|m|l|xl) ;; *) usage_error "--size is s, m, l or xl" ;; esac
  # A chair as a service (#994) that exists: its member and home stay as
  # they are; only the service is set up.
  if [ "$service" -eq 1 ] && [ -f "$dir/fleet.roster" ]; then svc_init_as "$chair" "$dir" "$svcbox"; return; fi
  validate_profiles "$agent" "$chair"
  if [ ! -f "$dir/fleet.roster" ]; then
    CREW_FLEET_WALK=1 "$CREW_ROOT/cli/crew" init --fleet "$chair" || die "could not make the $chair's fleet"
  fi
  if awk -v n="$name" '!/^[[:space:]]*(#|$)/ && $1 == n {f=1} END {exit !f}' "$dir/fleet.roster"; then
    echo "$chair: $name is already on the $chair's roster"
  else
    fleetconf_with_lock "$dir" chair_roster_append "$dir/fleet.roster" "$name $agent $chair size=$size" ||
      die "$chair: $(fleetconf_failed $? "could not add $name to $dir/fleet.roster")"
    echo "$chair: $name ($agent, size $size) on the $chair's roster"
  fi
  fleet_repo_write "$dir" "$repo" "the $chair's own repository (#934): its records, by label"
  echo "$chair: its home is $repo"
  if [ "$chair" = planner ] && [ "$service" -eq 1 ]; then
    # The planner as a service (#1042) keeps no repository and files nothing
    # as a login of its own: the engine acts as its App.
    echo "planner: as a service, its plans, proposals and decisions are kept in the host store; nothing is written to $repo"
  elif [ "$chair" = planner ]; then
    echo "planner: it reads every project fleet's repositories beside it"
    if [ -n "$login" ]; then
      local cur
      cur="$(policy_value TRUSTED_MINTERS)"
      case ",$cur," in *",$login,"*) ;; *) policy_set "TRUSTED_MINTERS=${cur:+$cur,}$login" && echo "planner: $login is a trusted minter for every fleet's triage" ;; esac
    else
      echo "planner: once its GitHub login is known, crew planner init --login <it> (or Host → Policy, TRUSTED_MINTERS) so every triage treats its issues as its own"
    fi
  fi
  if [ "$service" -eq 1 ]; then
    # A chair as a service (#994): its box is never brought up; the
    # member's line keeps its agent and its pool login for the service.
    svc_init_as "$chair" "$dir" "$svcbox"
    return
  fi
  echo "next: crew --fleet $chair up $name, then its credentials (crew --fleet $chair creds assign $name …); its login needs issue write on $repo$([ "$chair" = planner ] && echo " and every project repository"), nothing more"
}

# svc_init_as ROLE DIR BOX — svc_init run as the role's chair fleet (its
# store, its door): it stages and drains the role's box. cli/crew
# re-executes so when the caller is another fleet, as retire does.
svc_init_as() {
  if [ "$(cd "$CONFIG_DIR" 2>/dev/null && pwd -P)" != "$(cd "$2" && pwd -P)" ]; then
    CREW_FLEET_WALK=1 CREW_CONFIG_DIR="$2" exec "$CREW_ROOT/cli/crew" "$1" init --service --box "$3"
  fi
  svc_init "$1" "$2" "$3"
}

# svc_passes DRY — every role service's host pass, the role whose wake
# started longest ago first (svc_order): roles sharing a box take turns.
svc_passes() { local r; for r in $(svc_order); do svc_pass "$r" "${1:-0}"; done; }

# The walk's host section: the host pass, then the sentinel over what it left.
sched_then_sentinel() { sched_host_pass "$@"; sentinel_pass "${2:-0}"; svc_passes "${2:-0}"; remedy_pass "${2:-0}"; ask_pass "${2:-0}"; }

# crew sentinel — the sentinel chair (#941): its open findings, or init.
cmd_sentinel() { command -v python3 >/dev/null 2>&1 || die "python3 is required for 'crew sentinel'"; chair_cmd sentinel "$@"; }
# crew mechanic — the mechanic chair (#942).
cmd_mechanic() { chair_cmd mechanic "$@"; }

# crew queue [--json] | crew queue reject <source> <ref> [--reason <text>] |
# crew queue answer <box>:<id> (--option <id> | --text <words>) —
# Needs you from the command line (#932): the list the floor serves, the
# operator's "no" for a planner proposal, a mechanic remedy or a sentinel
# finding, and the answer to a judgment role's ask (#1016), through the same
# functions as the floor's buttons.
cmd_queue() {
  command -v python3 >/dev/null 2>&1 || die "python3 is required for 'crew queue'"
  case "${1:-}" in ''|--json|approve|reject|answer) ;; *) usage_error "usage: crew $(synopsis_of queue)" ;; esac
  CREW_CONFIG_DIR="$CONFIG_DIR" CREW_ACTOR="cli:${USER:-?}" CREW_QUEUE_FLEET="$FLEET_ID" python3 -c '
import sys
sys.path.insert(0, sys.argv[1])
from floor import queue
sys.exit(queue.main(sys.argv[2:]))' "$CREW_ROOT/fleet-floor/server" "$@"
}

# The last command is the status source returns, under set -e (#1058).
:
