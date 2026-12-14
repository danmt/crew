# cli/lib/hire.sh — putting a box on duty: the registries, the hire guards,
# hire_box, and new, create-all, hire, hire-all and up.
# Sourced by cli/crew; no module runs on its own (#1058).
# shellcheck shell=bash


# production_registry — the repository THIS checkout would seed into a box:
# the fleet's FLEET_REPO, one line or none (#1014). Every comparison against
# the production registry goes through this one reader.
production_registry() {
  fleet_repo
}
# planner_watch_repos — every repository the host's project fleets own (#938):
# what the planner reads beside its own. Derived at each use, so a fleet made or
# changed since is in it.
planner_watch_repos() {
  local id dir
  while IFS=$'\t' read -r id dir; do
    ! sched_is_chair "$id" || continue
    fleet_repo_of "$dir"
  done < <(fleet_dirs) | sort -u
}
is_planner_fleet() { [ "$(sched_fleet_id)" = "$SCHED_PLANNER_FLEET" ]; }
# tick_registry — the boards this fleet's tick reads: its own, and for the
# planner every project fleet's too.
tick_registry() {
  if is_planner_fleet; then { production_registry; planner_watch_repos; } | awk 'NF && !seen[$0]++'
  else production_registry; fi
}
# box_registry NAME — the repos.txt the box actually carries, or empty when it
# has none yet (install.sh seeds this box's own resolved default in that case).
#
# Through `registry_entries` too, and for `production_registry`'s reason: this
# is the OTHER side of hire_guard's production comparison, so an entry the box
# carries with a trailing space compares unequal to the same entry in the
# fleet's list and arms an off-roster box against production. That half is
# older than #488 — it is the asymmetry `tr -d '\r'` was added for, stopped one
# whitespace character short. The `tr` stays: it removes a carriage return
# anywhere in the line, where the strip only reaches the ends.
box_registry() {
  bxn "$1" 'grep -vE "^[[:space:]]*(#|\$)" ~/duty/repos.txt 2>/dev/null' 2>/dev/null \
    | tr -d '\r' | registry_entries - | sort || true
}

# fleet_static_identities — GitHub logins declared by the selected fleet.
# The roster names boxes and vendor profiles, not GitHub accounts, so its live
# identities are added separately below. Keep the source in a subshell: an
# operator fleet.conf is trusted configuration, but it must not overwrite this
# host CLI's state while we read three values from it.
fleet_static_identities() (
  FLEET_BENCH="" FLEET_TRIAGE="" FLEET_HUMAN=""
  # shellcheck disable=SC1090  # selected operator/shipped config, resolved above
  source "$FLEET_CONF"
  printf '%s\n' "$FLEET_BENCH" "$FLEET_TRIAGE" "$FLEET_HUMAN" | tr ' ' '\n'
)

# fleet_identities — configured participants plus authenticated roster boxes.
# A newly-created or logged-out box contributes nothing; the static bench and
# triage declarations still make detection useful before the whole fleet is up.
fleet_identities() {
  local name
  fleet_static_identities
  while read -r name; do
    if box_exists "$name"; then
      bxn "$name" 'gh api user --jq .login 2>/dev/null' 2>/dev/null | tr -d '\r' || true
    fi
  done < <(roster_names)
}

# foreign_actor_check — notice a likely second fleet on one of our boards.
# GitHub's repository event feed is shared board state, not a connection to
# another fleet. This deliberately warns after the fact and returns success:
# only operators decide which fleet keeps a repo, and this path never writes a
# registry (crew#70, option 2).
foreign_actor_check() {
  local allowed repo events parsed jq_err_file jq_err finding action actor
  allowed="$(fleet_identities | sed '/^$/d' | sort -u)"

  while read -r repo; do
    if ! events="$(engine_gh api -X GET "repos/$repo/events?per_page=100" 2>/dev/null)"; then
      echo "crew: NOTE one-repo-one-fleet: could not inspect recent board activity for $repo; overlap detection skipped" >&2
      continue
    fi
    jq_err_file="$(mktemp)"
    if ! parsed="$(printf '%s' "$events" | jq -r '
      .[] |
      if .type == "IssuesEvent" and .payload.action == "assigned" then
        ["claim", (.payload.assignee.login // .actor.login)]
      elif .type == "IssuesEvent" and .payload.action == "opened" then
        ["mint", .actor.login]
      elif .type == "PullRequestReviewEvent"
           and ((.payload.review.state // "") | ascii_downcase)
               as $state
           | ($state == "approved" or $state == "changes_requested") then
        ["verdict", .actor.login]
      else empty end |
      select(.[1] != null) | @tsv
    ' 2>"$jq_err_file")"; then
      jq_err="$(<"$jq_err_file")"
      rm -f "$jq_err_file"
      echo "crew: NOTE one-repo-one-fleet: unreadable recent board activity for $repo ($jq_err); overlap detection skipped" >&2
      continue
    fi
    rm -f "$jq_err_file"
    [ -n "$parsed" ] || continue
    finding="$(while IFS=$'\t' read -r action actor; do
      if ! grep -Fxq "$actor" <<<"$allowed"; then
        printf '%s\t%s\n' "$action" "$actor"
        break
      fi
    done <<<"$parsed")"
    [ -n "$finding" ] || continue
    IFS=$'\t' read -r action actor <<<"$finding"
    echo "crew: WARN one-repo-one-fleet: foreign $action by @$actor in registered repo $repo indicates another fleet may also govern it." >&2
    echo "crew: WARN registries LEFT UNCHANGED — the operators must decide which fleet keeps $repo." >&2
  done < <(production_registry)
}

# hire_guard NAME ALLOW_OFFROSTER — refuse to arm an OFF-ROSTER box against the
# production registry. Always prints the registry it is about to arm against.
#
# `crew hire` on a leftover crew-drill-* box turned it into a SECOND production
# agent, with nothing in the path saying so (#51). The drill's teardown had
# worked correctly — it restored the pre-drill repos.txt, and "pre-drill" IS
# the shipped registry example — and install.sh correctly left that registry
# alone, because seeding only happens when the file is absent. So a hand-hire
# to re-arm the box armed cron against production, and within one tick a drill
# box was doing author-side duty on a real repo under the same identity as the
# real fleet, racing it for the same work. That tick was benign. The next need
# not be.
#
# The test is STRUCTURAL rather than a name convention (#51's third bullet):
# roster membership, plus the registry the box will actually work. That reaches
# an ad-hoc box called anything at all, and it lets a genuine drill box be
# hired the moment its registry is a sandbox — which is the state
# drill/rehearsal.sh leaves it in while it runs. `crew upgrade --all` already
# draws this same line for the same reason (#37).
#
# The registry half asks whether the box's registry SHARES NOTHING with the
# production list, not whether it DIFFERS from it (#328). The two were one
# predicate while a narrowed registry could only be a sandbox; #488 made a
# per-box selection a SUBSET of the fleet-wide list, so an off-roster box can
# be narrowed and still name production repositories — and `!=` read that as
# "narrowed" and armed it against the repositories it kept, #51's finding at
# reduced size. Disjointness is the predicate that survives both: a drill
# box's sandbox shares nothing with production and hires; a selection that
# keeps one production repository is refused over that repository, by name.
#
# An EMPTY registry shares nothing with anything and hires, which is what the
# `!=` did for a box selected down to nothing against a non-empty list. The
# one state that moves with it is a fleet whose production list is ITSELF
# empty (a `crew init` whose repos.txt was never filled): equality refused that
# box over a production registry it then printed as nothing, and disjointness
# lets it through — there is no production repository for a second agent to
# race for.
hire_guard() {
  local name="$1" allow="$2" reg prod names shared
  prod="$(production_registry)"
  reg="$(box_registry "$name")"
  if [ -z "$reg" ]; then
    # The registry this box would get: the fleet's one repository (#1014).
    reg="$prod"
    if [ -z "$reg" ]; then
      echo "  registry: none yet — the fleet names no repository (FLEET_REPO), so install.sh will seed an empty one"
    else
      echo "  registry: none yet — install.sh will seed $(printf '%s' "$reg" | tr '\n' ' ')"
    fi
  else
    echo "  registry: $(printf '%s' "$reg" | tr '\n' ' ')"
  fi
  names="$(roster_names)"
  if grep -qx -- "$name" <<<"$names"; then return 0; fi
  shared="$(registry_overlap "$reg" "$prod")"
  if [ -z "$shared" ]; then return 0; fi
  if [ "$allow" -eq 1 ]; then
    echo "  NOTE: $name is off-roster and names PRODUCTION repositories ($(printf '%s' "$shared" | tr '\n' ' ')) — arming anyway (--allow-offroster)"
    return 0
  fi
  die "$name is not in $ROSTER, and hiring it would arm it against the PRODUCTION registry — it shares with the fleet's:
    $(printf '%s' "$shared" | tr '\n' ' ')
  That makes it a second production agent racing the fleet for the same work (#51).
  A registry that merely narrows production is still production: point it at one that
  shares NOTHING with the fleet's (for a drill box, drill/rehearsal.sh does exactly that),
  add it to the roster, or pass --allow-offroster if arming production is what you mean."
}

# registry_overlap REG PROD — the entries two registries share, one per line,
# in REG's order; empty when they are disjoint. Each side is one entry per
# line as `registry_entries` emits them. awk rather than `comm`, for the same
# reason `resolved_registry` gives: `comm` needs both sides sorted and says so
# on stderr when they are not, and this must not depend on which caller
# remembered to sort. A side that is the empty string arrives as one empty
# line, which names no repository and is never counted.
registry_overlap() { # REG PROD — the registry's rows that name a production repository
  # GitHub names are case-insensitive, so `Heavy-Duty/Crew` is `heavy-duty/crew`.
  awk 'NR==FNR { if ($0 != "") prod[tolower($0)] = 1; next } (tolower($0) in prod)' \
    <(printf '%s\n' "$2") <(printf '%s\n' "$1")
}

# convergence_guard NAME AGENT FORCE — refuse to arm a box whose tenant role
# never converged (#220). Returns 0 to proceed, 3 to SKIP.
#
# 3 rather than 1, and the distinction is the point: hire-all and up must count
# a skip apart from a failure, because they are different facts about the
# fleet. A failure is "this hire went wrong"; a skip is "this box was never
# eligible to be hired", and an operator reading a summary that merges them
# cannot tell a flaky install from a box that needs `rig bootstrap`.
#
# Hiring is the irreversible step — it installs the engine and arms cron — and
# arming a box whose vendor CLI was never installed produces a member that
# wakes every five minutes, fails, and writes the failure into its own duty.log
# where nobody is looking. The fleet then reports seven members and six work.
# Reporting alone does not close that: the table told the operator to hire this
# box, so the refusal is the load-bearing half.
convergence_guard() {
  local name="$1" agent="$2" force="$3" report conv
  report="$(rig_report "$name")"
  conv="$(convergence_of "$report")"
  [ "$conv" = converged ] && return 0
  # --force already meant "install over what is there regardless" — a version
  # match, a MODIFIED engine (#159). One flag, one meaning, and it carries here
  # too: the operator who knows better (a box converged out of band, a marker
  # lost to a hand-edit) needs a way through. It stays LOUD, because a forced
  # hire of an unconverged box is exactly the member that fails silently later.
  if [ "$force" -eq 1 ]; then
    echo "$name: NOT CONVERGED — $(convergence_detail "$report")"
    echo "  hiring anyway (--force): the engine installs and cron arms, but the agent still cannot run"
    return 0
  fi
  echo "$name: REFUSED — $(convergence_detail "$report")"
  echo "  $(convergence_recovery "$name" "$agent")"
  echo "  crew hire $name --force arms it anyway, if you know better"
  return 3
}

# hire_box NAME AGENT ROLE REF FORCE [ALLOW_OFFROSTER] — bake + arm; release
# versions skip when already installed, while development versions re-bake.
#
# Returns 3 when the box was SKIPPED for non-convergence — see convergence_guard.
# hired_box_disarmed NAME — rc 0 when the member is on duty and its crontab
# answers with no armed tick.sh line and no paused one: the state `crew hire`
# arms (#912). A paused box is Resume's to lift, not hire's: its commented
# line, or an operator intent other than on-duty, is rc 1. So is a crontab
# that cannot be read: a box nobody could ask is never armed on a guess. The
# two patterns are probe.sh's ::cron and pause.sh's marker, as engine_report
# reads them, so the CLI and the floor call the same box disarmed.
hired_box_disarmed() {
  local name="$1" counts armed paused
  [ "$(intent_of "$name")" = on-duty ] || return 1
  # shellcheck disable=SC2016  # expanded by the box's shell
  counts="$(bxn "$name" 'c="$(crontab -l 2>/dev/null || true)"; printf "cron-arm %s %s\n" "$(printf "%s\n" "$c" | grep -cE "^[^#].*tick\.sh" || true)" "$(printf "%s\n" "$c" | grep -cE "^#[[:space:]]*CREW-FLOOR-PAUSED" || true)"' 2>/dev/null | tr -d '\r' | grep '^cron-arm ' | tail -1)" || counts=""
  read -r _ armed paused <<<"$counts" || true
  case "$armed$paused" in ""|*[!0-9]*) return 1 ;; esac
  [ "$armed" -eq 0 ] && [ "$paused" -eq 0 ]
}

hire_box() {
  local name="$1" agent="$2" role="$3" ref="$4" force="$5" allow="${6:-0}"
  local want have have_version identity_args registry_arg
  # shellcheck disable=SC2016  # the single quotes are the install line's own, read by the box's shell
  identity_args="$(install_identity_args "$name" "$agent" "$role")${pool:+ --pool '$pool'}"
  registry_arg="$(registry_install_arg)"
  # The engine is resolved ONCE by the calling verb, at parse time, not here
  # per box. Resolving inside this loop meant a malformed --ref was validated
  # LAZILY: `crew hire-all --ref -bad` against an empty roster never reached
  # this line and exited 0, and `crew hire nosuchbox --ref -bad` died on the
  # missing box first. A malformed invocation must be refused before any state
  # is consulted (found by this PR's own regression assertion, round 3). It
  # also stops re-running `git rev-parse` once per box.
  want="$ENGINE_VERSION"
  # Convergence FIRST, before the registry guard and before the already-hired
  # shortcut. It is the most fundamental question of the three — "can this box
  # run an agent at all" comes before "which registry would it work" — and
  # asking it first means an unconverged box is never talked about as though
  # the only thing wrong with it were its registry.
  convergence_guard "$name" "$agent" "$force" || return 3
  # The guard runs BEFORE the already-hired shortcut: a box that is already
  # armed against the wrong registry is precisely the state an operator needs
  # told about, and "skipping" would hide it.
  hire_guard "$name" "$allow"
  have="$(hired_at "$name")"
  have_version="$(stamp_version "$have" 2>/dev/null || true)"
  if [[ "$want" == *-dev* ]]; then
    echo "$name: crew@$want is a development tree — re-baking even when the installed version matches"
  elif [ "$force" -eq 0 ] && [ "$have_version" = "$want" ]; then
    # A box named by `crew hire` that is hired but has no armed tick line is
    # re-installed at the same version with --arm-cron rather than skipped
    # (#912): every disarmed note names `crew hire <box>` as the fix, and the
    # skip made that note a no-op on a box already at this version. Only the
    # named verb does it (HIRE_ARMS_DISARMED, set by cmd_hire): `crew up` and
    # hire-all converge the roster, and a box disarmed on purpose (every
    # drill box, one disarmed by hand) is not armed by routine maintenance,
    # the rule `crew upgrade --all` keeps for the same reason (#37).
    if [ "${HIRE_ARMS_DISARMED:-0}" -eq 1 ] && hired_box_disarmed "$name"; then
      echo "$name: already hired at $have, but its cron is NOT armed — re-installing crew@$want to arm it"
    else
      echo "$name: already hired at $have — version $want matches, skipping"
      return 0
    fi
  fi
  echo "hiring $name  (role=$role agent=$agent crew@$want)"
  # The host copy's counts for it (#1024): a box hired again starts over.
  mirror_box_reset "$name"
  # D5's mark, BEFORE the install that invalidates the checkpoint (#589). Here
  # and not only in cmd_upgrade: this is the route `crew up` takes for every
  # roster box, and an engine that moves by it is no less past the checkpoint
  # for having moved by a hire. A refusal here installs nothing, so the box and
  # its checkpoint stay in agreement.
  checkpoint_stale_gate "$name" "$want" || return 1
  # --force already meant "re-install even when the version matches"; it now
  # also carries through install.sh's refusal to overwrite a MODIFIED engine
  # (#159). One flag, one meaning: install over what is there regardless.
  # An `if`, not `[ … ] && …`: under set -e that form kills the function
  # whenever force is 0, the same shape as the note in cmd_upgrade's loop.
  local force_arg=""
  if [ "$force" -eq 1 ]; then force_arg="--force"; fi
  if ! stage_engine "$name" ||
     ! stage_fleet_definition "$name" ||
     ! install_staged_engine "$name" "$identity_args $registry_arg --arm-cron $force_arg"; then
    cleanup_staged_engine "$name"
    echo "$name: hire FAILED — the engine is NOT installed and cron is NOT armed (output above)"
    # The same residual cmd_upgrade names, said in the same amount here: the
    # gate above marked the checkpoint stale for a move that then did not
    # happen, so a reset refuses this box until it is re-cut. The gate's own
    # STALE note has already printed, but the two routes that install an
    # engine saying different amounts about one state is the drift this
    # checkpoint spent a round removing. Guarded on the record, so a box that
    # never had one is not told about a mark that was never written.
    if [ -f "$(checkpoint_file "$name")" ]; then
      echo "  note: $name's $RESET_LABEL checkpoint was already marked stale for crew@$want and stays marked; a reset REFUSES this box until it is re-cut with: crew reset --cut $name"
    fi
    return 1
  fi
  # Its fleet's repository (#1014): a re-stage it owes is made now, through
  # the gate — the operator's when crew hire asked (HIRE_GATE_MODE) — since
  # this install armed its crontab; on a fleet with an epoch, a strict stage
  # that holds is recorded (#1028 r8 F), so its next cut carries it.
  if restage_owed "$name"; then
    member_restage_gate "$name" "${HIRE_GATE_MODE:-}" || return 1
  elif [ -n "$(fleet_repo_epoch)" ] && tick_restage "$name" strict >/dev/null 2>&1; then
    restage_done "$name"
  fi
  # Its task orders (#1013 r4): the install armed its crontab over any
  # pause, so an on-duty member goes through the one crontab resume — its
  # orders staged, an order's pause kept.
  [ "$(intent_of "$name")" != on-duty ] || task_cron_arm "$name" || true
  # The pool's assigned credentials, carried at hire (#774): a member hired
  # with `creds=` on its roster line is logged in by the system, not by hand.
  pool_fanout "$name" all "hire" || true
  if bxn "$name" 'gh auth status >/dev/null 2>&1'; then
    echo "$name: hired — on duty at the next 5-minute boundary"
  else
    echo "$name: hired but NOT authenticated — it idles loudly until you log it in: crew login $name gh (a token on stdin), or the floor's Credentials"
  fi
}

cmd_new() {
  need_box
  local role="" agent="" name="" from="" line=""
  # Positional first argument = a roster name.
  if [ $# -gt 0 ]; then
    case "$1" in --*) : ;; *) name="$1"; shift ;; esac
  fi
  while [ $# -gt 0 ]; do
    case "$1" in
      --role)  need_value "$@"; role="$2";  shift 2 ;;
      --agent) need_value "$@"; agent="$2"; shift 2 ;;
      --name)  need_value "$@"; name="$2";  shift 2 ;;
      --from)  need_value "$@"; from="$2";  shift 2 ;;
      --force)
        # shellcheck disable=SC2034  # read in cli/lib/box.sh
        CREW_DISK_FORCE=1; shift ;;
      *) usage_error "unknown argument '$1' (usage: crew new <roster-name> | crew new --role <r> --agent <a> [--name <n>] [--from <box>/<snap>] [--force])" ;;
    esac
  done
  if [ -n "$name" ] && [ -z "$role$agent" ]; then
    line="$(roster_line "$name")"
    [ -n "$line" ] || usage_error "'$name' is not in $ROSTER (or pass --role/--agent for an ad-hoc box)"
    read -r agent role from <<<"$line"
  fi
  if [ -z "$role" ] || [ -z "$agent" ]; then usage_error "usage: crew new <roster-name> | crew new --role <r> --agent <a>"; fi
  [ -n "$line" ] || one_role_check "$role" "crew new"
  validate_profiles "$agent" "$role"
  require_operator_config "crew new"
  if [ -z "$name" ]; then
    # A two-role line names the box by both, hyphenated: a comma is outside
    # incus's alphabet and would fail at create, past validation (#763 round 4).
    name="$agent-${role//,/-}"
    local i=2
    while box_exists "$name"; do name="$agent-${role//,/-}-$i"; i=$((i + 1)); done
  fi
  box_exists "$name" && die "'$name' already exists (crew hire $name to put it on duty)"

  create_box "$name" "$agent" "$role" "$from"
  # WHAT THIS SENTENCE MAY CLAIM IS DECIDED BY WHICH PATH JUST RAN (#679 D2,
  # and the fence triage widened onto this line on 2026-09-05). It used to read
  # "vendor CLI converging via the $agent-box template", and that was wrong
  # three ways at once. There is no box template any more — box 0.10.0 retired
  # the four agent spellings outright. <agent>-box is RIG's role, not box's
  # template, which is D2's whole distinction. And box_mint_fresh returns only
  # AFTER `rig bootstrap` has completed (shared/lib/box-mint.sh), so by the time
  # this prints, convergence is finished rather than in flight.
  #
  # The third error is the one a rewording alone still gets wrong: this same
  # response prints on the CLONE path, where there was no template, no rig and
  # no bootstrap at all — the box was copied from a gold snapshot that already
  # carried whatever it carried. So the sentence is BRANCHED rather than
  # corrected, and the clone half makes no claim about rig whatsoever.
  local minted
  if [ -n "$from" ]; then
    minted="copied from $from"
  else
    minted="vendor CLI converged by rig into the $agent-box role"
  fi
  cat <<EOF

$name is created — $minted.
No engine, no cron: it does nothing until hired. Next:

  crew login $name gh      # a token on stdin, never read back (or the floor's Credentials)
  crew hire $name          # joins the crew; on duty at the next 5-min boundary
  crew login $name agent   # its agent's login, once hired
                           #   (or by hand: box shell $name, then $(login_hint "$agent"))

(a NEW GitHub identity per box; for a reviewer decide the panel= changes first)
EOF
  return 0
}

cmd_create_all() {
  max_args create-all 0 "$@"
  need_box
  require_operator_config "crew create-all"
  local name agent role from made=0 existing=0 failed=0 failed_names="" held=0 held_names=""
  while read -r name agent role from; do
    validate_profiles "$agent" "$role"
    if box_exists "$name"; then
      echo "$name: exists"
      existing=$((existing + 1))
    elif ! disk_growth_gate "$name" "no box is created"; then
      # The disk guard (#993): held, and the rest of the roster goes on.
      held=$((held + 1)); held_names="${held_names}${held_names:+, }$name"
    else
      if create_box "$name" "$agent" "$role" "$from"; then
        made=$((made + 1))
      else
        failed=$((failed + 1))
        failed_names="${failed_names}${failed_names:+, }$name"
      fi
    fi
  done < <(read_roster)
  echo
  if [ "$held" -ne 0 ]; then
    echo "create-all: $held HELD by the disk guard ($held_names) — the pool is past its critical mark; re-run once it is back under (crew disk)"
  fi
  if [ "$failed" -eq 0 ] && [ "$existing" -eq 0 ]; then
    echo "$made created. Next: log each new box into GitHub (crew login <box> gh, or the floor's Credentials;"
  else
    echo "create-all: $made created, $existing existing, $failed failed${failed_names:+ ($failed_names)}."
    echo "Next: log each new box into GitHub (crew login <box> gh, or the floor's Credentials;"
  fi
  echo "a token on stdin, never read back), then 'crew hire-all', then each agent: crew login <box> agent."
  if [ "$failed" -ne 0 ] || [ "$held" -ne 0 ]; then return 1; fi
}

cmd_hire() {
  need_box
  local name="${1:-}"; shift || true
  case "$name" in ""|--*) usage_error "usage: $(synopsis_of hire)" ;; esac
  local role="" agent="" ref="HEAD" force=0 allow=0 explicit_profile=0 line="" pool=""
  local roster_agent="" roster_role=""
  while [ $# -gt 0 ]; do
    case "$1" in
      --role)  need_value "$@"; role="$2";  explicit_profile=1; shift 2 ;;
      --agent) need_value "$@"; agent="$2"; explicit_profile=1; shift 2 ;;
      --ref)   need_value "$@"; ref="$2";   shift 2 ;;
      --force) force=1;    shift ;;
      # Deliberately NOT --force: that means "re-bake an already-hired box",
      # and overloading it would let a routine re-bake wave the registry check
      # through as a side effect (#51).
      --allow-offroster) allow=1; shift ;;
      --pool)  need_value "$@"; pool="$2"; shift 2 ;;
      *) usage_error "unknown argument '$1'" ;;
    esac
  done
  case "$pool" in *[!A-Za-z0-9._:-]*) usage_error "--pool must be a safe token (letters, digits, . _ : -)" ;; esac
  resolve_engine "$ref"
  require_operator_config "crew hire"
  refuse_foreign_fleet_box "$name" "crew hire"
  box_exists "$name" || die "no box named '$name' — crew new $name first"
  line="$(roster_line "$name")"
  if [ -n "$line" ] && [ "$explicit_profile" -eq 1 ]; then
    read -r roster_agent roster_role _ <<<"$line"
    usage_error "$name is declared as agent=$roster_agent role=$roster_role in $ROSTER; remove --agent/--role (the roster in force is authoritative)"
  fi
  if [ -z "$role$agent" ]; then
    [ -n "$line" ] || usage_error "'$name' is not in $ROSTER — pass --role and --agent"
    read -r agent role _ <<<"$line"
  fi
  if [ -z "$role" ] || [ -z "$agent" ]; then usage_error "--role and --agent go together"; fi
  [ "$explicit_profile" -eq 0 ] || one_role_check "$role" "crew hire"
  validate_profiles "$agent" "$role"
  foreign_actor_check
  # 3 is hire_box's SKIP status, which only the fleet verbs need to tell apart
  # from a failure: for a single named box the operator asked for one hire and
  # did not get it, so it collapses to crew's ordinary "the world is not ready"
  # 1 — the same code cmd_status uses for a box that does not exist (#97), and
  # the same one `crew hire nosuchbox` already exits with. Leaving 3 to escape
  # would put a third meaning on crew's exit surface for no caller's benefit.
  # An unhired member comes back on duty here (#898): its box brought up,
  # its crontab live again, and then the hire, which skips (3) a box already
  # at this version — for a member coming back that skip is the success.
  local was_off=0
  if [ "$(intent_of "$name")" = off-duty ]; then
    was_off=1
    tick_conf_knobs
    intent_clear "$name"
    member_bring_up "$name" defer || { intent_set "$name" off-duty; die "$name did not come up — it stays off duty"; }
    echo "  $name: back on duty"
  fi
  local rc=0
  # The box is named, so a hired box found disarmed is armed rather than
  # skipped (#912); hire_box reads this through bash's dynamic scope.
  local HIRE_ARMS_DISARMED=1 HIRE_GATE_MODE=operator
  hire_box "$name" "$agent" "$role" "$ref" "$force" "$allow" || rc=$?
  # A hire is the operator's (#1028 F5): a re-stage it owes is made after the
  # install, and one that fails is said and goes ahead, as crew start does.
  if { [ "$rc" -eq 0 ] || [ "$rc" -eq 3 ]; } && restage_owed "$name" && [ "$(box_state "$name")" = running ]; then
    member_restage_gate "$name" operator
  fi
  case "$rc" in
    0) return 0 ;;
    3) [ "$was_off" -eq 0 ] || return 0; return 1 ;;
    *) return "$rc" ;;
  esac
}

cmd_hire_all() {
  need_box
  # Beyond codex's list, same class and one step worse: an unknown flag was
  # SILENTLY IGNORED here, so `crew hire-all --dry-run` hired the whole fleet
  # while reading like a rehearsal. The table now declares this verb's
  # synopsis, so anything else is malformed and says so.
  local ref="HEAD"
  if [ "$#" -gt 0 ]; then
    case "$1" in
      --ref) need_value "$@"; ref="$2"; shift 2 ;;
      *) usage_error "unknown argument '$1' (usage: $(synopsis_of hire-all))" ;;
    esac
    [ "$#" -eq 0 ] || usage_error "usage: $(synopsis_of hire-all)"
  fi
  resolve_engine "$ref"
  require_operator_config "crew hire-all"
  local name agent role _from hired=0 failed=0 skipped=0 skipped_names="" rc
  foreign_actor_check
  while read -r name agent role _from; do
    validate_profiles "$agent" "$role"
    if ! box_exists "$name"; then
      echo "$name: not created — crew new $name first"
      continue
    fi
    if [ -n "$(fleet_claiming_box "$name")" ]; then
      echo "$name: REFUSED — fleet '$(fleet_claiming_box "$name")' on this host already lists it (a box belongs to exactly one fleet)"
      failed=$((failed + 1))
      continue
    fi
    # An unhired member comes back only by name (#898): `crew hire $name`.
    if [ "$(intent_of "$name")" = off-duty ]; then
      echo "$name: off duty — left alone (crew hire $name puts it back)"
      continue
    fi
    # `|| rc=$?`, not a bare call: crew's top-level `set -e` used to kill
    # hire-all on the first failing box, so one failed engine convergence
    # blocked the ENTIRE fleet (#49). A fleet verb reports what it could not
    # do and carries on; the summary below is what makes the failure loud.
    # Same reason one unconverged box (rc 3) must not stop the run either — it
    # is counted and named, never fatal (#220).
    rc=0
    hire_box "$name" "$agent" "$role" "$ref" 0 || rc=$?
    case "$rc" in
      0) hired=$((hired + 1)) ;;
      3) skipped=$((skipped + 1)); skipped_names="${skipped_names}${skipped_names:+, }$name" ;;
      *) failed=$((failed + 1)) ;;
    esac
  done < <(read_roster)
  echo
  echo "hire-all: $hired hired, $skipped skipped, $failed failed"
  # NAMED, not just counted. A count tells the operator something is wrong; the
  # name is what they act on, and this whole issue exists because a table full
  # of equals never named the one box that could not work.
  #
  # "not confirmed converged" rather than "rig bootstrap failed", because the
  # skip set holds two different facts: a box that answered and has no marker,
  # and a box that answered nothing at all (stopped, unreachable). Both refuse
  # — an unreadable marker is NOT converged — but only the first is a failed
  # bootstrap, and a summary asserting the stronger one would send an operator
  # to `rig bootstrap` for a box that is merely switched off. The per-box line
  # above already carries the accurate reason for each.
  if [ "$skipped" -ne 0 ]; then
    echo "  not confirmed converged (reason printed above for each): $skipped_names"
  fi
  # A skip is not success: `crew hire-all` is run by automation, and an rc of 0
  # with a member missing from the fleet is the same silent partial outage this
  # issue is about, one level up.
  if [ "$failed" -ne 0 ] || [ "$skipped" -ne 0 ]; then return 1; fi
}

cmd_up() {
  need_box
  # Same silently-ignored-flag defect as hire-all above: `crew up --dry-run`
  # is the ONLY accepted form, and anything else used to converge the fleet
  # without a word.
  # `crew up <box>` (#815) is the same convergence for ONE roster member:
  # created if missing, started if stopped, hired — and no other member is
  # read, created, started or hired. It is what the floor's per-member Create
  # runs, so adding one line never converges the rest of the roster with it.
  local dry=0 only=""
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --dry-run) dry=1; shift ;;
      -*) usage_error "unknown argument '$1' (usage: $(synopsis_of up))" ;;
      *) [ -z "$only" ] || usage_error "usage: $(synopsis_of up)"; only="$1"; shift ;;
    esac
  done
  [ -f "$ROSTER" ] || die "no roster at $ROSTER"
  if [ -n "$only" ] && ! read_roster | awk -v b="$only" '$1 == b {f=1} END {exit !f}'; then
    die "up: '$only' is not a member of this fleet's roster ($ROSTER) — add its line first"
  fi
  # --dry-run is a read: it is exactly how an operator inspects a host that has
  # no configuration yet, so it keeps working and carries the banner. The
  # converging form creates boxes and arms cron, so it refuses.
  if [ "$dry" -eq 1 ]; then fallback_banner; else require_operator_config "crew up"; fi
  # #831: no fleet, nothing to plan — never the examples' members.
  if no_fleet_yet; then return 0; fi
  # The fleet's store exists from the first converge (#758): created here if
  # absent, never on a dry run, and never a reason for `up` to stop.
  [ "$dry" -eq 1 ] || store_init
  fleet_rules_report

  # The platform check, at the earliest point on this verb that knows the host
  # (#679 D12). `up` is where a fleet is converged, so it is where a floor is
  # worth stating; the installer states the same finding in the same words at
  # the other end. It REPORTS and never refuses (#679 D14) — `crew up` on a
  # below-floor box still converges the fleet, and every call site keeps its own
  # consequence. Silent when everything is at or above its floor, so this is
  # invisible on a healthy host.
  #
  # Before require_operator_config would put it ahead of a refusal, and after
  # the roster read would put it behind one — a platform floor an operator
  # meets only once their configuration is complete is the surprise D12 is
  # about, one step further in.
  #
  # $ROSTER is handed down rather than re-resolved: the rig half reads the
  # guests, and the guests it may read are the ones crew was asked about, which
  # is the same scope `cmd_up` itself keeps and the same one `crew upgrade
  # --all` intersects to. This resolution is the fleet's only one.
  report_platform "$(crew_version 2>/dev/null || echo unknown)" "$ROSTER"

  # `up` takes no --ref, but hire_box now consumes the globals the caller
  # resolves — so it resolves HEAD once here, for the same reason and with the
  # same "once, not per box" property.
  resolve_engine HEAD
  local name agent role from state failed=0 skipped=0 skipped_names="" rc conv
  local new_box=0 would_create=0 would_start=0 would_hire=0 would_hold=0 disk_held=0 disk_held_names=""
  foreign_actor_check
  while read -r name agent role from; do
    [ -z "$only" ] || [ "$name" = "$only" ] || continue
    validate_profiles "$agent" "$role"
    if [ -n "$(fleet_claiming_box "$name")" ]; then
      if [ "$dry" -eq 1 ]; then
        echo "$name: WOULD REFUSE — fleet '$(fleet_claiming_box "$name")' on this host already lists it (a box belongs to exactly one fleet)"
        continue
      fi
      echo "$name: REFUSED — fleet '$(fleet_claiming_box "$name")' on this host already lists it (a box belongs to exactly one fleet); take it out of that roster first"
      failed=$((failed + 1))
      continue
    fi
    # The operator's hold wins over convergence (#898): a stopped, paused or
    # unhired member is not started or hired here — `crew start`, `crew
    # resume` and `crew hire` are the verbs that lift each.
    if box_exists "$name" && intent_held "$name"; then
      echo "$name: $(intent_of "$name") by the operator — left alone"
      continue
    fi
    new_box=0
    if ! box_exists "$name"; then
      new_box=1
      if [ "$dry" -eq 1 ] && ! disk_growth_gate "$name" "no box is created" >/dev/null; then
        # The dry run says what the real one would do, the disk guard included (#993).
        echo "$name: WOULD hold (disk critical) — no box is created"
        would_hold=$((would_hold + 1))
        continue
      elif [ "$dry" -eq 1 ]; then
        echo "$name: WOULD create ($agent/$role${from:+ from $from})"
        would_create=$((would_create + 1))
      elif ! disk_growth_gate "$name" "no box is created"; then
        # The disk guard (#993): this box is held, the rest of the roster goes on.
        disk_held=$((disk_held + 1)); disk_held_names="${disk_held_names}${disk_held_names:+, }$name"
        continue
      else
        create_box "$name" "$agent" "$role" "$from"
      fi
    else
      state="$(box_state "$name")"
      if [ "$state" = "stopped" ]; then
        # `box start` in a roster loop gets the same /dev/null as bxn: any
        # `box` subcommand that inherits stdin can drain the FIFO this loop is
        # reading from (#48).
        if sleep_is_asleep "$name"; then
          # A sleeper is a converged member (#993): left asleep, and the
          # host tick or crew start wakes it with its memory.
          echo "$name: deep asleep — left asleep (the host tick wakes it on work; crew start $name wakes it now)"
          continue
        elif [ "$dry" -eq 1 ] && ! disk_growth_gate "$name" "it is not started" >/dev/null; then
          echo "$name: WOULD hold (disk critical) — not started"
          would_hold=$((would_hold + 1))
          continue
        elif [ "$dry" -eq 1 ]; then
          echo "$name: WOULD start"
          would_start=$((would_start + 1))
        elif ! disk_growth_gate "$name" "it is not started"; then
          # The disk guard (#993): said above; not hired stopped, and the rest
          # of the roster goes on. The host tick starts it once back under.
          disk_held=$((disk_held + 1)); disk_held_names="${disk_held_names}${disk_held_names:+, }$name"
          continue
        else
          sched_start_note "$name"
          box start "$name" </dev/null
          echo "$name: started"
          # Owed a re-stage (#1014): made before it stays up on duty.
          if restage_owed "$name"; then
            # The tick's knobs, read here for its ready wait (it was unset
            # under set -u, and the whole of crew up died on it).
            [ -n "${HOST_TICK_READY_S:-}" ] || tick_conf_knobs
            if ! tick_box_ready "$name" "$HOST_TICK_READY_S" >/dev/null 2>&1; then
              echo "$name: its guest did not answer within ${HOST_TICK_READY_S}s — taken down again: it owes a re-stage, made at its next start"
              box down "$name" </dev/null >/dev/null 2>&1 || true
              continue
            fi
            member_restage_gate "$name" || continue
          fi
          # Its task orders (#1013 r4): the disk it starts from may hold old
          # ones and a live crontab — staged, and an order's pause kept,
          # through the one crontab resume.
          if task_has_orders "$name" || [ -e "$(task_dir)/$name.unstaged" ]; then
            [ -n "${HOST_TICK_READY_S:-}" ] || tick_conf_knobs
            if ! tick_box_ready "$name" "$HOST_TICK_READY_S" >/dev/null 2>&1; then
              echo "$name: its guest did not answer within ${HOST_TICK_READY_S}s — taken down again: its task orders are staged at its next start"
              box down "$name" </dev/null >/dev/null 2>&1 || true
              continue
            fi
            task_cron_arm "$name" || true
          fi
        fi
      fi
    fi
    if [ "$dry" -eq 0 ]; then
      # Same reasoning as hire-all: one box must not abort the convergence, and
      # an unconverged box (rc 3) is skipped and named rather than fatal (#220).
      rc=0
      hire_box "$name" "$agent" "$role" HEAD 0 || rc=$?
      case "$rc" in
        0) : ;;
        3) skipped=$((skipped + 1)); skipped_names="${skipped_names}${skipped_names:+, }$name" ;;
        *) failed=$((failed + 1)) ;;
      esac
    else
      # A dry run that says WOULD hire about a box the real run will refuse
      # tells the same lie the NOTE column told, one verb over — and --dry-run
      # is precisely what an operator reads BEFORE the irreversible verb, so it
      # is the last place that lie can still be cheap to correct.
      if [ "$new_box" -eq 1 ]; then
        echo "$name: WOULD hire (new box — engine crew@$ENGINE_VERSION, cron armed)"
        would_hire=$((would_hire + 1))
      else
        conv="$(convergence_of "$(rig_report "$name")")"
      fi
      if [ "$new_box" -eq 0 ] && [ "$conv" = converged ]; then
        echo "$name: WOULD hire (currently: $(hired_at "$name"))" 2>/dev/null || echo "$name: WOULD hire"
        would_hire=$((would_hire + 1))
      elif [ "$new_box" -eq 0 ]; then
        echo "$name: WOULD SKIP — not converged; crew hire $name would refuse"
      fi
    fi
  done < <(read_roster)

  if [ "$dry" -eq 1 ]; then
    echo
    echo "up --dry-run: $would_create would be created, $would_start started, $would_hire hired$([ "$would_hold" -eq 0 ] || echo ", $would_hold held by the disk guard")"
  fi

  if [ "$dry" -eq 0 ] && [ "$skipped" -ne 0 ]; then
    echo
    echo "up: $skipped box(es) SKIPPED — not confirmed converged: $skipped_names"
    echo "    they are NOT on duty; each printed its own reason above"
  fi

  if [ "$dry" -eq 0 ] && [ "$failed" -ne 0 ]; then
    echo
    echo "up: $failed box(es) could NOT be hired — see the errors above"
  fi

  if [ "$disk_held" -ne 0 ]; then
    echo
    echo "up: $disk_held box(es) HELD by the disk guard — the pool is past its critical mark: $disk_held_names"
    echo "    re-run crew up once it is back under (crew disk)"
  fi

  if [ "$dry" -eq 0 ]; then
    echo
    echo "auth:"
    while read -r name _agent _role _from; do
      [ -z "$only" ] || [ "$name" = "$only" ] || continue
      if bxn "$name" 'gh auth status >/dev/null 2>&1' 2>/dev/null; then
        echo "  $name: logged in"
      else
        echo "  $name: AWAITING LOGIN  (crew login $name gh, or the floor's Credentials)"
      fi
    done < <(read_roster)
    echo
    echo "boxes on this host but not in the roster (left alone):"
    comm -23 <(box_names | sort) <(roster_names | sort) | off_roster_lines || true
  fi
  # Convergence that could not converge must not exit 0: `crew up` is what
  # automation runs, and a success rc is the only thing most callers read. A
  # SKIP counts for that purpose exactly as a failure does — the fleet is short
  # a member either way, and the whole defect being closed here is a short
  # fleet that reads as a full one.
  # A box the disk guard held (#993) is a short fleet too: never exit 0 on it.
  if [ "$dry" -eq 0 ] && { [ "$failed" -ne 0 ] || [ "$skipped" -ne 0 ] || [ "$disk_held" -ne 0 ]; }; then return 1; fi
}

# The last command is the status source returns, under set -e (#1058).
:
