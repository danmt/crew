# cli/lib/config.sh — crew policy, config, pressure, flow and operator.
# Sourced by cli/crew; no module runs on its own (#1058).
# shellcheck shell=bash


# crew policy — the host's policy (#935): show it, or set keys in host.conf.
# The floor's Host → Policy runs exactly `crew policy set …`.
cmd_policy() {
  case "${1:-}" in
    ""|--json) [ "$#" -le 1 ] || usage_error "usage: $(synopsis_of policy)"; policy_show "${1:-}" ;;
    set)
      shift
      [ "$#" -gt 0 ] || usage_error "usage: crew policy set KEY=VALUE..."
      local rc=0
      policy_set "$@" || rc=$?
      case "$rc" in
        0) echo "policy: set $(policy_redact_pairs "$@") in $(policy_file)"; host_job_log "policy set $(policy_redact_pairs "$@") by ${CREW_ACTOR:-${SUDO_USER:-$(id -un)}}" 2>/dev/null || true ;;
        2) exit 2 ;;
        *) die "policy: could not write $(policy_file)" ;;
      esac ;;
    *) usage_error "unknown argument $(fleetconf_named "$1") (usage: $(synopsis_of policy))" ;;
  esac
}

# crew config — a fleet's settings (#1015): read every key with where its
# value comes from, or write the console-writable ones as overrides in the
# fleet's own fleet.conf (sleep.<member> on its roster line). The floor's
# /api/config runs exactly this. The fleet is named on the line, so a host of
# several fleets never guesses.
cmd_config() {
  local sub="${1:-}" fleet dir json=0 dry=0 key="" arg
  local -a rest=()
  [ -n "$sub" ] || usage_error "usage: $(synopsis_of config)"
  shift
  fleet="${1:-}"
  case "$fleet" in ''|-*) usage_error "crew config $sub needs a fleet (usage: $(synopsis_of config))" ;; esac
  shift
  for arg in "$@"; do
    case "$arg" in
      --json) json=1 ;;
      --dry-run) case "$sub" in get|alert) usage_error "config $sub takes no --dry-run" ;; esac; dry=1 ;;
      --host-only) [ "$sub" = alert ] || usage_error "only config alert takes --host-only"
        # shellcheck disable=SC2034  # read in shared/lib/host/fleetconf.sh
        FLEETCONF_ALERT_HOST_ONLY=1 ;;
      --*) usage_error "unknown argument $(fleetconf_named "$arg") (usage: $(synopsis_of config))" ;;
      *) rest+=("$arg") ;;
    esac
  done
  dir="$(fleetconf_dir_of "$fleet")" ||
    die "config: no fleet $(fleetconf_named "$fleet") on this host ($(fleets_dir); 'default' is the one fleet a run is pointed at outside it)"
  [ -f "$dir/fleet.conf" ] || die "config: fleet $fleet has no fleet.conf in $dir"
  command -v jq >/dev/null 2>&1 || die "jq is required for 'crew config'"
  case "$sub" in
    get)
      [ "${#rest[@]}" -le 1 ] || usage_error "config get names at most one key (usage: $(synopsis_of config))"
      key="${rest[0]:-}"
      local grc=0
      fleetconf_show "$fleet" "$dir" "$key" "$json" || grc=$?
      case "$grc" in
        0) ;;
        3) die "config: could not read every setting of $dir/fleet.conf — nothing listed" ;;
        *) echo "crew: config: no key $(fleetconf_named "$key") in fleet $fleet (writable: $(fleetconf_keys | paste -sd' ' -) and ${FLEETCONF_SLEEP_PREFIX}<member>)" >&2
           exit 2 ;;
      esac ;;
    set|unset)
      local rc=0
      fleetconf_change "$fleet" "$dir" "$sub" "$dry" "$json" ${rest[@]+"${rest[@]}"} || rc=$?
      case "$rc" in 0) ;; 2) exit 2 ;; 75) exit 75 ;; *) exit 1 ;; esac ;;
    alert)
      [ "${#rest[@]}" -eq 0 ] || usage_error "config alert takes only the fleet (usage: $(synopsis_of config))"
      fleetconf_alert "$fleet" "$dir" "$json" ;;
    *) usage_error "unknown argument $(fleetconf_named "$sub") (usage: $(synopsis_of config))" ;;
  esac
}

# crew pressure — contention, capacity and accounts (#945-#947): the host
# pass's history (sched/history.sqlite, written every tick) beside every
# fleet's spend. The floor's Host → Pressure reads exactly this.
cmd_pressure() {
  local json=0 hours=24 f rc=0
  while [ $# -gt 0 ]; do
    case "$1" in
      --json) json=1; shift ;;
      --hours) need_value "$@"; hours="$2"; shift 2 ;;
      -h|--help) show_help pressure; return 0 ;;
      *) usage_error "crew pressure: unknown option '$1' (usage: $(synopsis_of pressure))" ;;
    esac
  done
  if ! [[ "$hours" =~ ^[0-9]+$ ]] || [ "$hours" -lt 1 ] || [ "$hours" -gt 720 ]; then
    usage_error "crew pressure: --hours takes 1 to 720"
  fi
  command -v python3 >/dev/null 2>&1 || die "python3 is required for 'crew pressure' (stdlib only)"
  f="$(mktemp)"
  cmd_usage --json >"$f" 2>/dev/null || : >"$f"
  if [ "$json" -eq 1 ]; then
    python3 "$CREW_ROOT/fleet-floor/server/floor/pressure.py" report --state "$HOST_STATE_DIR" --hours "$hours" --spend "$f" || rc=$?
  else
    python3 "$CREW_ROOT/fleet-floor/server/floor/pressure.py" report --state "$HOST_STATE_DIR" --hours "$hours" --spend "$f" \
      | python3 -c '
import json, sys
p = json.load(sys.stdin)
def h(s): return "-" if s is None else ("%dm" % (s // 60) if s < 3600 else "%.1fh" % (s / 3600.0))
def gib(b): return "-" if b is None else "%.1f GiB" % (b / 1073741824.0)
n, c, k = p["now"], p["contention"], p["capacity"]
print("pressure — the last %d h, %d host passes" % (p["hours"], p["passes"]))
if n:
    print("  now: %d awake, %d held (longest %s); memory %s of %s, %s idle" % (n["awake"], n["held"], h(n["longest_wait_s"]), gib(n["awake_bytes"]), gib(n["budget_bytes"]), gib(n["idle_bytes"])))
print("  held: %.1f box-hours — %s" % (c["held_box_hours"], ", ".join("%s %s" % (k2, h(v)) for k2, v in c["by_cause_s"].items() if v) or "nothing held"))
print("  time to wake: p50 %s, p90 %s over %d wakes" % (h(c["wake_p50_s"]), h(c["wake_p90_s"]), c["wakes"]))
for w in c["wake_by_class"]:
    if w["n"]: print("    %-10s p50 %-6s p90 %-6s (%d)" % (w["name"], h(w["p50_s"]), h(w["p90_s"]), w["n"]))
u = k["utilization_avg"]
print("  budget: %s average, %s peak; %d stopped for room; boot p50 %s" % ("-" if u is None else "%d%%" % round(u * 100), "-" if k["utilization_peak"] is None else "%d%%" % round(k["utilization_peak"] * 100), k["evicted"], h(k["boot_p50_s"])))
for a in p["accounts"]:
    hr = "-" if a["headroom"] is None else "%d%%" % round(a["headroom"] * 100)
    print("  account %-20s headroom %-5s limited %.1fh in 7d, %d hit(s), %d died at launch" % (a["account"], hr, a["limited_hours_7d"], a["limit_hits"], a["wasted_24h"]))
' || rc=$?
  fi
  rm -f "$f"
  return "$rc"
}

# crew flow — the work moving through the fleets' repositories (#948): merged
# PRs in 7 days off the engine App's GraphQL, cached 15 minutes per
# repository under sched/flow/.
cmd_flow() {
  local json=0 refresh=0 id dir repo cache q usage rc=0 now mt
  local -a pages=()
  while [ $# -gt 0 ]; do
    case "$1" in
      --json) json=1; shift ;;
      --refresh) refresh=1; shift ;;
      -h|--help) show_help flow; return 0 ;;
      *) usage_error "crew flow: unknown option '$1' (usage: $(synopsis_of flow))" ;;
    esac
  done
  command -v python3 >/dev/null 2>&1 || die "python3 is required for 'crew flow' (stdlib only)"
  mkdir -p "$(sched_dir)/flow"
  q="$(python3 "$CREW_ROOT/fleet-floor/server/floor/pressure.py" flow-query)"
  now="$(date +%s)"
  while IFS=$'\t' read -r id dir; do
    [ -n "$dir" ] || continue
    ! sched_is_chair "$id" || continue
    while read -r repo; do
      [ -n "$repo" ] || continue
      cache="$(sched_dir)/flow/${repo//\//__}.json"
      mt="$(stat -c %Y "$cache" 2>/dev/null || echo 0)"
      if [ "$refresh" -eq 1 ] || [ $((now - mt)) -ge 900 ] || [ ! -s "$cache" ]; then
        if engine_gh api graphql -f query="$q" -F owner="${repo%%/*}" -F name="${repo#*/}" >"$cache.tmp" 2>"$cache.err"; then
          mv -f "$cache.tmp" "$cache"
        else
          # Say why: gh's first line is GitHub's own reason (#963).
          echo "flow: $repo unreadable ($(sed -n '1{s/^gh: //;p}' "$cache.err")) — its last answer stands" >&2
          rm -f "$cache.tmp"
        fi
        rm -f "$cache.err"
      fi
      [ -s "$cache" ] && pages+=(--page "$repo=$id=$cache")
    done < <(fleet_repo_of "$dir")
  done < <(sched_fleets)
  usage="$(mktemp)"
  cmd_usage --json >"$usage" 2>/dev/null || : >"$usage"
  if [ "$json" -eq 1 ]; then
    python3 "$CREW_ROOT/fleet-floor/server/floor/pressure.py" fold-flow "${pages[@]}" --spend "$usage" || rc=$?
  else
    python3 "$CREW_ROOT/fleet-floor/server/floor/pressure.py" fold-flow "${pages[@]}" --spend "$usage" | python3 -c '
import json, sys
p = json.load(sys.stdin)
def h(s): return "-" if s is None else ("%dm" % (s // 60) if s < 3600 else ("%.1fh" % (s / 3600.0) if s < 172800 else "%.1fd" % (s / 86400.0)))
print("flow — merged in the last %d days" % p["days"])
print("  %-32s %6s %8s %8s %7s %7s %9s" % ("repository", "merged", "lead p50", "lead p90", "rounds", "CI p50", "$/merged"))
for r in p["repos"] + [dict(p["total"], repo="all")]:
    c = r.get("cost_per_merged_usd")
    print("  %-32s %6d %8s %8s %7s %7s %9s" % (r["repo"], r["merged"], h(r["lead_p50_s"]), h(r["lead_p90_s"]), "-" if r["rounds_avg"] is None else r["rounds_avg"], h(r["ci_p50_s"]), "-" if c is None else "%.2f" % c))
' || rc=$?
  fi
  rm -f "$usage"
  return "$rc"
}

# crew operator — the floor's logins (#923); the work is shared/lib/host/operators.sh.
cmd_operator() {
  local sub="${1:-list}"; shift || true
  case "$sub" in
    list) operator_list "$@" ;;
    add) operator_add "$@" ;;
    rm|remove) operator_rm "$@" ;;
    *) usage_error "usage: $(synopsis_of operator)" ;;
  esac
}

# The last command is the status source returns, under set -e (#1058).
:
