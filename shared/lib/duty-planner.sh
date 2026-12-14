# shellcheck shell=bash
# duty-planner.sh — the planner (#938): intent across repositories.
#
# Sourced by duty.sh on a box whose roles include `planner`. The planner's registry
# is its own repository first (HOME: plans, proposals, decision records) and,
# after it, every repository the host's fleets own, which the host stages in.
#
# Two lanes, each bought only when something asks for it:
#   planner — the items that moved: an open issue labelled LABEL_CROSS_REPO in any
#          repository (an escalation a fleet's triage left), and an issue in
#          HOME new or changed since the planner last looked (a request, a
#          proposal the operator labelled `approved`). Answered items go to
#          the .seen-planner ledger (`<repo>#<n> <updatedAt>`), which the host's
#          wake reads too, so one change wakes the planner once.
#   plan — the daily pass at PLANNER_PLAN_HOUR (host time), and on Mondays the
#          weekly digest. Stamped in .plan-last as the date it ran.
#
# What the planner may do is in its prompts, and PLANNER_AUTONOMY (staged from the
# host's policy) decides whether a plan, a cross-repo child or a priority move
# of more than one step is done or proposed.

_planner_autonomy_rules() {
  if [ "${PLANNER_AUTONOMY:-propose}" = direct ]; then
    printf '%s\n' "Act directly on plans, cross-repo children and routing. A priority move of more than one step is still a proposal (an issue in the home repository labelled \`proposal\`, stating exactly what you will change), carried out once the operator labels it \`approved\`."
  else
    printf '%s\n' "Propose before you file. A plan, a child issue in another repository, or a priority move of more than one step is a PROPOSAL: an issue in the home repository labelled \`proposal\` that states exactly what you will file or change, and where. Do none of it until the operator labels that issue \`approved\`; then carry it out as written. A priority move of one step, a comment, and a decision record you make directly."
  fi
}

# _planner_items HOME REPOS… — "id ts kind title" lines for what moved, newest
# state per item; the ledger filters what was answered at that timestamp.
_planner_items() {
  local home="$1" r out; shift
  for r in "$@"; do
    out="$(gh issue list -R "$r" --state open --label "${LABEL_CROSS_REPO:-cross-repo}" --limit 50 \
      --json number,updatedAt,title --jq '.[] | "\(.number)\t\(.updatedAt)\t\(.title)"' 2>/dev/null)" \
      || { warn "planner: $r unreadable — its escalations wait for the next tick"; continue; }
    while IFS=$'\t' read -r n ts title; do
      if [ -n "$n" ]; then printf '%s#%s %s escalation %s\n' "$r" "$n" "$ts" "$title"; fi
    done <<<"$out"
  done
  out="$(gh issue list -R "$home" --state open --limit 100 \
    --json number,updatedAt,title,labels --jq '.[] | select([.labels[].name] | index("decision") | not) | "\(.number)\t\(.updatedAt)\t\(.title)"' 2>/dev/null)" \
    || { warn "planner: $home unreadable — its own items wait for the next tick"; return 0; }
  # `if`, never `[ … ] && printf`: an empty list still reads one empty line,
  # and a false test as the loop's last status returned 1 here, which ended
  # duty.sh under `set -e` with no message on every tick of a planner whose
  # home had no open issue (#962).
  while IFS=$'\t' read -r n ts title; do
    if [ -n "$n" ]; then printf '%s#%s %s home %s\n' "$home" "$n" "$ts" "$title"; fi
  done <<<"$out"
  return 0
}

_planner_plan_due() {
  local hour today last
  case ",${WAKE_REASON:-}," in *",plan#daily,"*) return 0 ;; esac
  hour="$(date +%H)"; today="$(date +%F)"
  last="$(cat "$DUTY_DIR/.plan-last" 2>/dev/null || true)"
  [ "$last" != "$today" ] && [ "$((10#$hour))" -ge "$((10#${PLANNER_PLAN_HOUR:-06}))" ]
}

duty_planner() {
  local home repos=() r dir items fresh prompt ledger="$DUTY_DIR/.seen-planner"
  # The planner as a service (#1042): while the host's switch names a service
  # box (staged into this box's conf/fleet.conf), the service plans and this
  # box stands down — one planner, not two.
  if [ -n "${PLANNER_SERVICE_BOX:-}" ]; then
    log "planner: the planner runs as a service in $PLANNER_SERVICE_BOX — this box stands down (no session)"; return 0
  fi
  while IFS= read -r r; do [ -n "$r" ] && repos+=("$r"); done < <(read_repo_list "$REPOS_FILE")
  # Every project fleet's repositories, staged by the host beside its own.
  while IFS= read -r r; do
    [ -n "$r" ] && [ "$r" != "${repos[0]:-}" ] && repos+=("$r")
  done < <(read_repo_list "$DUTY_DIR/planner-repos.txt" 2>/dev/null)
  [ "${#repos[@]}" -gt 0 ] || { warn "planner: no repositories staged — its home repository goes first in repos.txt"; return 0; }
  home="${repos[0]}"
  dir="$WORK_DIR/${home//\//__}"
  ensure_checkout "$home" "$dir" || return 0

  # The lane for events.
  items="$(_planner_items "$home" "${repos[@]}")"
  fresh="$(printf '%s\n' "$items" | awk 'NF' | ledger_filter "$ledger")"
  if [ -n "$fresh" ]; then
    log "planner: $(printf '%s\n' "$fresh" | awk 'NF' | wc -l | tr -d ' ') item(s) moved — launching planner session"
    local rules items_block
    rules="$(_planner_autonomy_rules)"
    items_block="$(printf '%s\n' "$fresh" | awk 'NF { id=$1; kind=$3; $1=$2=$3=""; sub(/^ +/, ""); printf "- %s %s: %s\n", kind, id, $0 }')"
    prompt="$(render_prompt planner.txt ME="$ME" HOME="$home" REPOS="${repos[*]}" AUTONOMY="${PLANNER_AUTONOMY:-propose}" AUTONOMY_RULES="$rules" ITEMS="$items_block" LABEL_CROSS_REPO="${LABEL_CROSS_REPO:-cross-repo}" LABEL_NEEDS_TRIAGE="${LABEL_NEEDS_TRIAGE:-needs-triage}" PRIORITY_PREFIX="${LABEL_PRIORITY_PREFIX:-priority:}")"
    run_session planner "$home" "$dir" "${TIMEOUT_PLANNER:-1800}" "$prompt"
    if [ "${RUN_SESSION_RC:-1}" = 0 ]; then
      printf '%s\n' "$fresh" | awk 'NF { print $1, $2 }' | ledger_commit "$ledger"
    fi
  else
    log "planner: nothing moved — no planner session"
  fi

  # The daily pass.
  if _planner_plan_due; then
    local digest=""
    [ "$(date +%u)" != 1 ] || digest="It is Monday: write the weekly digest as an issue in $home titled \"Digest — week of $(date +%F)\" (what moved in each repository, what is blocked on what, the order of the next week, and what the week's work cost — tokens, sessions and dollars by fleet and account, read from $DUTY_DIR/spend.json, the host's own reading), and close the previous digest."
    log "planner: the daily planning pass"
    local rules
    rules="$(_planner_autonomy_rules)"
    prompt="$(render_prompt plan.txt ME="$ME" HOME="$home" REPOS="${repos[*]}" AUTONOMY="${PLANNER_AUTONOMY:-propose}" AUTONOMY_RULES="$rules" DIGEST="$digest" LABEL_CROSS_REPO="${LABEL_CROSS_REPO:-cross-repo}" LABEL_NEEDS_TRIAGE="${LABEL_NEEDS_TRIAGE:-needs-triage}" PRIORITY_PREFIX="${LABEL_PRIORITY_PREFIX:-priority:}")"
    run_session plan "$home" "$dir" "${TIMEOUT_PLAN:-2700}" "$prompt"
    [ "${RUN_SESSION_RC:-1}" != 0 ] || date +%F >"$DUTY_DIR/.plan-last"
  fi
  return 0
}
