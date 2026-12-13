#!/usr/bin/env bash
# claim-issue.sh — claim one ready issue without building through a crossed race.
set -euo pipefail

if [ "$#" -ne 3 ]; then
  echo "usage: claim-issue.sh <owner/repo> <issue-number> <login>" >&2
  exit 2
fi

REPO="$1"
NUM="$2"
ME="$3"

# The operator's orders on this member (#1013), as the host staged them: under
# the no-new-claims hold nothing is claimed, and an issue the operator
# cancelled on this member went back for ANOTHER one — not taken again for
# TASK_CANCEL_AVOID_DAYS. The gate every claim passes, so a session cannot
# claim past them.
DUTY_DIR="${DUTY_DIR:-$HOME/duty}"
TASK_LIB="$(cd "$(dirname "$0")/../lib" 2>/dev/null && pwd)/duty-tasks.sh"
if [ -r "$TASK_LIB" ]; then
  # shellcheck source=shared/lib/duty-tasks.sh
  source "$TASK_LIB"
  if task_orders_no_new_claims; then
    echo "$REPO#$NUM: the operator's no-new-claims hold stands for this member (crew finish); not claiming" >&2
    exit 1
  fi
  case " $(task_cancelled_recent "$REPO") " in
    *" $NUM "*)
      echo "$REPO#$NUM: the operator cancelled it on this member — it went back for another member; not claiming" >&2
      exit 1 ;;
  esac
fi

issue_json() {
  gh issue view "$NUM" -R "$REPO" --json state,labels,assignees
}

withdraw_self() {
  if ! gh issue edit "$NUM" -R "$REPO" --remove-assignee "$ME" >/dev/null 2>&1; then
    echo "$REPO#$NUM: failed to withdraw @$ME after a lost claim; the board needs a hand" >&2
  fi
}

restore_ready_if_unowned() {
  local current
  if ! current="$(issue_json)"; then
    echo "$REPO#$NUM: cannot inspect failed claim repair; ready could not be restored and the board needs a hand" >&2
    return 0
  fi
  # The before term records that this process owned the ready-label mutation;
  # keep that provenance with the post-state guards even after claimable passed.
  if jq -e --argjson before "$before" '
    .state == "OPEN"
    and ([$before.labels[].name] | index("ready")) != null
    and ([.labels[].name] | index("ready")) == null
    and (.assignees | length) == 0
  ' >/dev/null <<<"$current"; then
    local -a label_args=(--add-label ready)
    if jq -e '([.labels[].name] | index("claimed")) != null' >/dev/null <<<"$current"; then
      label_args=(--remove-label claimed --add-label ready)
    fi
    if ! gh issue edit "$NUM" -R "$REPO" "${label_args[@]}" >/dev/null 2>&1; then
      echo "$REPO#$NUM: failed claim repair; ready could not be restored and the board needs a hand" >&2
    fi
  fi
}

lose_claim() {
  local winner="${1:-unknown}"
  withdraw_self
  restore_ready_if_unowned
  if [ "$winner" != unknown ]; then
    gh issue comment "$NUM" -R "$REPO" \
      --body "Withdrawing — claim race with @$winner, who claimed first. Releasing to them." \
      >/dev/null 2>&1 || true
  fi
}

claimable() {
  jq -e '
    .state == "OPEN"
    and ([.labels[].name] | index("ready")) != null
    and ([.labels[].name] | index("claimed")) == null
    and (.assignees | length) == 0
  ' >/dev/null
}

before="$(issue_json)" || {
  echo "$REPO#$NUM: cannot read issue; not claiming" >&2
  exit 1
}
if ! claimable <<<"$before"; then
  echo "$REPO#$NUM: no longer open, ready, unclaimed, and unassigned; not claiming" >&2
  exit 1
fi

if ! gh api "repos/$REPO/labels/claimed" >/dev/null 2>&1; then
  echo "$REPO#$NUM: required label 'claimed' is missing or unreadable; not claiming" >&2
  exit 1
fi

if ! gh issue edit "$NUM" -R "$REPO" \
  --add-assignee "$ME" --remove-label ready --add-label claimed >/dev/null; then
  lose_claim
  echo "$REPO#$NUM: claim mutation failed" >&2
  exit 1
fi

# A deterministic tie-break only works after competing writes have had time
# to arrive. Tests set this to zero; production deliberately waits 30 seconds.
sleep "${CLAIM_SETTLE_SECONDS:-30}"

after="$(issue_json)" || {
  lose_claim
  echo "$REPO#$NUM: cannot verify claim; withdrew @$ME and repaired an unowned queue item if visible" >&2
  exit 1
}

if ! jq -e --arg me "$ME" '
  .state == "OPEN"
  and ([.labels[].name] | index("claimed")) != null
  and ([.labels[].name] | index("ready")) == null
  and ([.assignees[].login] | index($me)) != null
' >/dev/null <<<"$after"; then
  lose_claim
  echo "$REPO#$NUM: claim state changed unexpectedly; withdrew @$ME" >&2
  exit 1
fi

current="$(jq -c '[.assignees[].login]' <<<"$after")"
timeline="$(gh api --paginate "repos/$REPO/issues/$NUM/timeline?per_page=100")" || {
  lose_claim
  echo "$REPO#$NUM: cannot read claim timeline; withdrew @$ME" >&2
  exit 1
}
winner="$(jq -r -s --argjson current "$current" '
  add
  | [ .[]
      | select(.event == "assigned" and .assignee.login != null)
      | .assignee.login as $login
      | select(($current | index($login)) != null) ]
  | sort_by(.created_at, .assignee.login)
  | .[0].assignee.login // empty
' <<<"$timeline")" || {
  lose_claim
  echo "$REPO#$NUM: cannot determine claim winner; withdrew @$ME" >&2
  exit 1
}

if [ "$winner" = "$ME" ]; then
  exit 0
fi

lose_claim "${winner:-unknown}"
echo "$REPO#$NUM: crossed claim race; winner is @${winner:-unknown}, withdrew @$ME" >&2
exit 1
