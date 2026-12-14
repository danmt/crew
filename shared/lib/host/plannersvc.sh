# shellcheck shell=bash
# shared/lib/host/plannersvc.sh — the planner as a service, from the host
# (#1042): its descriptor and hooks on the role-agnostic layer
# (shared/lib/host/rolesvc.sh). Sourced by cli/crew after it.
#
# THE SWITCH: PLANNER_SERVICE_BOX=<box> in the planner chair fleet's
# fleet.conf, unset by default; `crew planner init --service` sets it, on a
# pristine server the one step that turns the planner on. The planner keeps
# no repository: its records are in the planner chair fleet's store
# (fleet-floor/server/floor/plans.py), and nothing is written to its
# FLEET_REPO.
#
# WHAT IT ANSWERS, through the layer's ledger (rolesvc.sh, THE LEDGER), each
# marked handed by the floor once the engine stored its answer:
#   plan:<date>      today's plan, from the host's PLANNER_PLAN_HOUR until the
#                    store holds it
#   digest:<week>    the week's digest (its weekly plan), from Monday's hour
#                    on, until the store holds it
#   request:<id>     an operator's open request (crew planner request)
#   esc:<repo>#<n> <stamp>
#                    an open cross-repo escalation in a project repository,
#                    read as the engine's App: its routing is always a card
#                    (filing waits for the maintainer, #986). Its stamp is
#                    its title and body and its newest comment not the App's
#                    (plans.py _esc_stamp): the App's own routing comment
#                    never hands it to the planner again. A route or a
#                    decision naming it answers it.
# At most 8 a wake. Each is staged with the picture (plans.py stage: every
# project repository's open issues, its recent activity on a plan or digest
# wake, the store's plan, digest, proposals and decisions, and the per-class
# autonomy) as planner.json, the host's own copy beside it
# (planner-staged.json) and each of the last 24 wakes' (staged.d/), which
# plans.py checks every message against, by the wake it names.
#
# THE WAKE, as rolesvc.sh runs it: one run of crew-svc@planner.service in the
# box, as crew-svc-planner-host, which runs
#
#     /usr/bin/env -i PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 \
#       /opt/crew/shared/bin/crew-service-wake.sh planner host --mode <events|plan|digest> --timeout <s>
#
# A wake that writes a plan or the digest has PLANNERSVC_PLAN_TIMEOUT_S
# (1800, the operator's ruling) and its unit's deadline is raised past it;
# any other has the wake's own 900.

PLANNERSVC_PLAN_TIMEOUT_S=1800
PLANNERSVC_EVENTS_TIMEOUT_S=900

# shellcheck disable=SC2034  # the descriptor, read by rolesvc.sh
svc_role_planner() {
  SVC_IN=items; SVC_ONE=item; SVC_OUT=answers; SVC_STAGE=planner.json
  SVC_LIST_JQ='[.items[] | .label // .key] | join(" ")'
  SVC_LEDGER=1; SVC_MAX=8; SVC_HISTORY=24
}

# plans_py ARGS… — floor/plans.py, the planner's records (CREW_PLANS_PY: the suite's seam).
plans_py() {
  if [ -n "${CREW_PLANS_PY:-}" ]; then "$CREW_PLANS_PY" "$@"; return; fi
  CREW_HOST_STATE_DIR="$HOST_STATE_DIR" python3 "$CREW_ROOT/fleet-floor/server/floor/plans.py" "$@"
}

plannersvc_store() { printf '%s/store/fleet.sqlite\n' "$(svc_dir_of planner)"; }

# plannersvc_repo_args — `--repo <repo>=<fleet>` for every project fleet's
# repository (the chairs' never).
plannersvc_repo_args() {
  local id dir r
  while IFS=$'\t' read -r id dir; do
    [ -n "$id" ] || continue
    ! sched_is_chair "$id" || continue
    r="$(fleet_repo_of "$dir")"
    [ -z "$r" ] || printf '%s\n' --repo "$r=$id"
  done < <(sched_fleets)
}

plannersvc_unreadable() { echo "the planner's store could not be read"; }
plannersvc_none() { echo "nothing waits for the planner (no plan due, no request, no escalation)"; }

# plannersvc_items HOME SD — every open item (the layer leaves out the handed
# and caps the wake).
plannersvc_items() {
  local cross
  local -a args
  mapfile -t args < <(plannersvc_repo_args)
  cross="$(svc_conf "$(svc_dir_of planner)" LABEL_CROSS_REPO)"
  plans_py items --store "$(plannersvc_store)" ${args[@]+"${args[@]}"} \
    --cross-label "${cross:-cross-repo}" --plan-hour "$(policy_value PLANNER_PLAN_HOUR)"
}

# plannersvc_staged HOME BOXES — planner.json (stdin: the items).
plannersvc_staged() {
  local -a args
  mapfile -t args < <(plannersvc_repo_args)
  plans_py stage --store "$(plannersvc_store)" --wake "$SVC_WAKE_ID" ${args[@]+"${args[@]}"}
}

# plannersvc_blocked HOME — every escalation and every act is read or applied
# as the engine's App: with none, the pass says so once.
plannersvc_blocked() {
  engine_configured && return 1
  echo "no engine App, nothing can be read or applied (the engine reads the repositories and acts as its App: Credentials → Engine on the floor gives it one)"
}

# The wake's mode, from what was just staged (svc_pass's own `staged`), and
# its timeout: a plan or the digest gets the longer one.
# shellcheck disable=SC2034  # read by svc_pass
plannersvc_wake_extra() {
  local mode t st="${staged:-}"
  [ -n "$st" ] || st='{}'
  mode="$(jq -r '.mode // "events"' <<<"$st" 2>/dev/null)"
  case "$mode" in plan|digest) t="$PLANNERSVC_PLAN_TIMEOUT_S" ;; *) mode=events; t="$PLANNERSVC_EVENTS_TIMEOUT_S" ;; esac
  SVC_WAKE_EXTRA=(--mode "$mode" --timeout "$t"); SVC_WAKE_NOTE="$mode, ${t}s"; SVC_WAKE_TIMEOUT="$t"
}
