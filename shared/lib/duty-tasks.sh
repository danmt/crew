# shellcheck shell=bash
# duty-tasks.sh — the operator's orders on one claim, as the box reads and
# carries them out (#1013). The host keeps the orders (shared/lib/host/tasks.sh)
# and stages them whole as $DUTY_DIR/task-orders.txt:
#
#   parked <repo>#<n>         set aside: still this member's claim, but never
#                             resumed, never in the build slot, never a round,
#                             a red check or a rebase this member owes
#   next <repo>#<n> <ts>      unparked: dispatched as this member's next work,
#                             once per <ts> (.unparked-done keeps which)
#   hold no-new-claims        claim no ready issue; everything else goes on
#
# The builder reads it every tick (duty-builder.sh); task-order.sh carries out
# a park, a cancel or an unpark on the board, as this member, once the run the
# claim was in has ended.

task_orders_file() { printf '%s/task-orders.txt' "$DUTY_DIR"; }

# _task_orders_lines KIND REPO — `<num> [rest]` for KIND lines naming REPO.
_task_orders_lines() {
  awk -v k="$1" -v r="$2" '
    $1 == k {
      n = split($2, a, "#")
      if (n == 2 && a[1] == r && a[2] ~ /^[0-9]+$/) { $1 = ""; $2 = ""; sub(/^ +/, ""); print a[2] (length($0) ? " " $0 : "") }
    }' "$(task_orders_file)" 2>/dev/null || true
}

# task_orders_parked REPO — the issue numbers set aside in REPO, space-separated.
task_orders_parked() { _task_orders_lines parked "$1" | awk '{ print $1 }' | paste -sd' ' -; }

# task_orders_no_new_claims — rc 0 while the operator's no-new-claims hold stands.
task_orders_no_new_claims() { grep -qx 'hold no-new-claims' "$(task_orders_file)" 2>/dev/null; }

# task_orders_next_due REPO — `<num> <ts>` per unparked claim not yet
# dispatched for that unpark.
task_orders_next_due() {
  local num ts
  while read -r num ts _; do
    [ -n "$num" ] || continue
    grep -qxF "$1#$num $ts" "$DUTY_DIR/.unparked-done" 2>/dev/null || printf '%s %s\n' "$num" "$ts"
  done < <(_task_orders_lines next "$1")
}

# task_orders_next_done REPO NUMS — the unparks of NUMS dispatched: recorded
# against the unpark's own timestamp, so a later unpark of the same claim is
# its own wake. Called only once the session ran to completion.
task_orders_next_done() {
  local num ts
  while read -r num ts _; do
    [ -n "$num" ] || continue
    case " $2 " in *" $num "*) ;; *) continue ;; esac
    grep -qxF "$1#$num $ts" "$DUTY_DIR/.unparked-done" 2>/dev/null || printf '%s#%s %s\n' "$1" "$num" "$ts" >>"$DUTY_DIR/.unparked-done"
  done < <(_task_orders_lines next "$1")
}

# task_cancelled_recent REPO — the issue numbers of REPO this member had
# cancelled within TASK_CANCEL_AVOID_DAYS (7): the operator handed them back
# for ANOTHER member, so this one does not claim them again meanwhile.
task_cancelled_recent() {
  local cutoff
  cutoff=$(( $(date +%s) - ${TASK_CANCEL_AVOID_DAYS:-7} * 86400 ))
  awk -v r="$1" -v c="$cutoff" '
    { n = split($1, a, "#"); if (n == 2 && a[1] == r && $2 + 0 >= c) print a[2] }' "$DUTY_DIR/.cancelled" 2>/dev/null \
    | sort -un | paste -sd' ' -
}

# task_cancelled_unclaimed REPO — the issue numbers of REPO the operator
# cancelled on this member that it does not claim again now: their pull
# requests stay open as drafts (the engine closes no PR — the session or a
# person does), and this member never resumes them. Unknown claims read as
# none, so a re-claimed issue's PR is left alone for one tick, never resumed
# by mistake.
task_cancelled_unclaimed() {
  local all mine
  all="$(awk -v r="$1" '{ n = split($1, a, "#"); if (n == 2 && a[1] == r) print a[2] }' "$DUTY_DIR/.cancelled" 2>/dev/null | sort -un | paste -sd' ' -)"
  [ -n "$all" ] || return 0
  mine="$(gh issue list -R "$1" --state open --label "${LABEL_CLAIMED:-claimed}" --assignee "$ME" \
    --json number --jq '.[].number' 2>/dev/null | paste -sd' ' -)"
  task_drop_nums "$all" "$mine"
}

# _task_redraft REPO PR — the pull request back to draft (#1018), as the
# engine's round-close conversion does it; nonzero where it could not.
_task_redraft() {
  local id
  id="$(gh pr view "$2" -R "$1" --json id --jq .id 2>/dev/null)" || return 1
  [ -n "$id" ] || return 1
  # shellcheck disable=SC2016  # a GraphQL variable, for gh to bind
  gh api graphql -f query='mutation($id:ID!){
    convertPullRequestToDraft(input:{pullRequestId:$id}){pullRequest{isDraft}}
  }' -f id="$id" >/dev/null 2>&1
}

# task_drop_ready_lines REPO NUMS — stdin the builder's ready lines
# (`<repo>#<n> <updatedAt>`), without those issues.
task_drop_ready_lines() {
  awk -v r="$1" -v nums=" $2 " '{ split($1, a, "#"); if (a[1] == r && index(nums, " " a[2] " ")) next; print }'
}

# task_prs_for_issues LISTING NUMS — the PR numbers in a `gh pr list` LISTING
# (headRefName requested) whose head is a build branch of one of the issue
# NUMS: `build/<n>-…`, the branch shape every claim builds on.
task_prs_for_issues() {
  [ -n "${2// /}" ] || return 0
  jq -r --arg nums "$2" '
    ($nums | split(" ") | map(select(length > 0))) as $ns
    | .[] | select((.headRefName // "") as $h | any($ns[]; . as $n | $h | startswith("build/" + $n + "-")))
    | .number' <<<"$1" 2>/dev/null | paste -sd' ' -
}

# task_drop_prs LISTING PRS — the listing without those pull requests. A
# listing jq cannot read is returned unchanged and said: over-dispatching one
# tick is recoverable, a listing lost is not.
task_drop_prs() {
  local out
  [ -n "${2// /}" ] || { printf '%s' "$1"; return 0; }
  if out="$(jq -c --arg nums "$2" '
      ($nums | split(" ") | map(select(length > 0) | tonumber)) as $ns
      | map(select(.number as $x | any($ns[]; . == $x) | not))' <<<"$1" 2>/dev/null)"; then
    printf '%s' "$out"
  else
    warn "task orders: a listing could not be filtered for the parked PRs ($2) — read whole this tick" >&2
    printf '%s' "$1"
  fi
}

# task_drop_nums LIST NUMS — LIST (space-separated) without NUMS.
task_drop_nums() {
  local n out=""
  for n in $1; do
    case " $2 " in *" $n "*) ;; *) out="$out $n" ;; esac
  done
  printf '%s' "${out# }"
}

# --- carrying an order out (task-order.sh) -----------------------------------

# _task_pr REPO NUM — `<number> <isDraft> <headRefName>` of this member's open
# pull request on a build branch of NUM, or nothing.
_task_pr() {
  gh pr list -R "$1" --state open --author "$ME" --json number,isDraft,headRefName 2>/dev/null \
    | jq -r --arg p "build/$2-" '[.[] | select((.headRefName // "") | startswith($p))] | sort_by(.number) | last // empty | "\(.number) \(.isDraft) \(.headRefName)"' 2>/dev/null || true
}

# _task_save_commits PATH BRANCH — commits on BRANCH's worktree that its remote
# branch does not hold (a hard stop can land between a commit and its push)
# go to `wip/BRANCH` through the push gate. Never the build branch itself: a
# push the session did not finish is never finished for it, so no branch is
# left half-pushed. Prints one line; rc 1 when the commits stay in the box.
_task_save_commits() {
  local path="$1" branch="$2" remote url head rsha hits ref="wip/$2"
  remote="$(_wt_preserve_remote "$path")" || { echo "unsaved $branch: its worktree has no remote — the work stays in the box at $path"; return 1; }
  url="$(git -C "$path" remote get-url "$remote" 2>/dev/null)" || { echo "unsaved $branch: its remote is unreadable — the work stays in the box at $path"; return 1; }
  head="$(git -C "$path" rev-parse HEAD 2>/dev/null)" || { echo "unsaved $branch: its HEAD is unreadable — the work stays in the box at $path"; return 1; }
  rsha="$(git -C "$path" ls-remote "$remote" "refs/heads/$branch" 2>/dev/null | awk 'NR == 1 { print $1 }')"
  if [ "$rsha" = "$head" ] || { [ -n "$rsha" ] && git -C "$path" merge-base --is-ancestor "$head" "$rsha" 2>/dev/null; }; then
    echo "clean $branch"; return 0
  fi
  if hits="$(printf 'refs/heads/%s %s refs/heads/%s %s\n' "$ref" "$head" "$ref" 0000000000000000000000000000000000000000 \
      | _wt_push_gate_hits "$path" "$url")"; then
    echo "unsaved $branch: the secrets gate refused its unpushed commits ($(printf '%s' "$hits" | paste -sd';' -)) — they stay in the box at $path"
    return 1
  fi
  git -C "$path" push -q "$remote" "$head:refs/heads/$ref" 2>/dev/null \
    || { echo "unsaved $branch: the push of $ref failed — the work stays in the box at $path"; return 1; }
  echo "saved $remote $ref $head $(_wt_shown_url "$url") -"
}

# _task_save_work REPO NUM — the leftover work of every worktree on a build
# branch of NUM, saved to its `wip/` ref through the secrets gate: the
# uncommitted part by _wt_preserve (#993's capture, which carries unpushed
# commits under it), the committed-but-unpushed part by _task_save_commits.
# The worktree is never touched. One line per branch: `saved <remote> <ref>
# <sha> <url> <staged>`, `clean <branch>`, or `unsaved <branch>: <why>`; rc 1
# when any work stays only in the box.
_task_save_work() {
  local repo="$1" num="$2" dir branch path dirt out errf prc rc=0
  dir="$WORK_DIR/${repo//\//__}"
  [ -d "$dir/.git" ] || return 0
  errf="$(mktemp "${TMPDIR:-/tmp}/task-save.XXXXXX")" || return 1
  while read -r branch path; do
    { [ -n "$branch" ] && [ -d "$path" ]; } || continue
    if ! dirt="$(_wt_dirt "$path")"; then
      echo "unsaved $branch: git could not read its worktree — the work stays in the box at $path"; rc=1; continue
    fi
    if [ -z "$dirt" ]; then
      _task_save_commits "$path" "$branch" || rc=1
      continue
    fi
    prc=0
    out="$(_wt_preserve "$path" "$branch" 2>"$errf")" || prc=$?
    case "$prc" in
      0) echo "saved $(_task_shown_saved "$out")" ;;
      3) echo "unsaved $branch: the secrets gate refused it ($(sed 's/^secret: //' "$errf" | head -1)) — the work stays in the box at $path"; rc=1 ;;
      *) echo "unsaved $branch: its wip/ push did not land — the work stays in the box at $path"; rc=1 ;;
    esac
  done < <(git -C "$dir" worktree list --porcelain 2>/dev/null \
    | awk -v p="refs/heads/build/$num-" '/^worktree /{ w = substr($0, 10) } /^branch /{ b = $2; if (index(b, p) == 1) { sub("^refs/heads/", "", b); print b, w } }')
  rm -f "$errf"
  return "$rc"
}

# _task_shown_saved LINE — _wt_preserve's record with the url's credentials cut.
_task_shown_saved() {
  local remote ref sha url staged
  read -r remote ref sha url staged <<<"$1"
  printf '%s %s %s %s %s' "$remote" "$ref" "$sha" "$(_wt_shown_url "$url")" "${staged:--}"
}

# _task_saved_text SAVED — the save lines as the comment's sentences.
_task_saved_text() {
  local kind rest remote ref sha url
  while read -r kind rest; do
    case "$kind" in
      saved)
        read -r remote ref sha url _ <<<"$rest"
        # shellcheck disable=SC2016  # backticks are the comment's markdown
        printf -- '- leftover work saved to `%s` on `%s` (`%s`): `git fetch %s %s && git checkout FETCH_HEAD`\n' "$ref" "$remote" "${sha:0:12}" "$url" "$ref" ;;
      unsaved) printf -- '- NOT saved off the box: %s\n' "$rest" ;;
    esac
  done <<<"$1"
}

# _task_handoff_text REPO PR — the handoff note (#760): the PR body's Worklog
# and Round log, fetched and saved as every dispatch does, or the saved copy.
_task_handoff_text() {
  local note
  [ -n "$2" ] || { printf '(no pull request yet — nothing was pushed for it)\n'; return 0; }
  note="$(_handoff_fetch "$1" "$2" 2>/dev/null || true)"
  [ -n "${note//[[:space:]]/}" ] || note="(the pull request carries no \`## Worklog\` yet)"
  printf '%s\n' "$note"
}

_task_label_exists() { gh api "repos/$1/labels/$2" >/dev/null 2>&1; }

_task_issue_has_label() {
  local names
  names="$(gh issue view "$2" -R "$1" --json labels --jq '.labels[].name' 2>/dev/null)" || return 1
  grep -qxF "$3" <<<"$names"
}

# task_order_claims — stdin: the repositories. This member's claims,
# `<repo>#<n>` per line; rc 1 when a repository could not be read (said).
task_order_claims() {
  local repo nums n rc=0
  while IFS= read -r repo; do
    [ -n "$repo" ] || continue
    if ! nums="$(gh issue list -R "$repo" --state open --label "${LABEL_CLAIMED:-claimed}" --assignee "$ME" \
        --limit 100 --json number --jq '.[].number' 2>/dev/null)"; then
      echo "unreadable $repo"; rc=1; continue
    fi
    for n in $nums; do printf '%s#%s\n' "$repo" "$n"; done
  done
  return "$rc"
}

# task_order_park REPO NUM ACTOR BOX — set the claim aside on the board: its
# work saved, its pull request back to draft (#1018: a ready PR is the panel's,
# and nobody is building it now), the `parked` label where the repository
# defines one, and one comment saying what was kept and how it comes back.
task_order_park() {
  local repo="$1" num="$2" actor="$3" box="$4" pr="" draft="" head="" saved body pr_line label="${LABEL_PARKED:-parked}"
  read -r pr draft head <<<"$(_task_pr "$repo" "$num")"
  saved="$(_task_save_work "$repo" "$num")" || true
  [ -z "$saved" ] || printf '%s\n' "$saved" | sed 's/^/  /'
  if [ -n "$pr" ] && [ "$draft" = false ]; then
    if _task_redraft "$repo" "$pr"; then echo "  $repo#$pr: returned to draft"
    else echo "  $repo#$pr: could NOT be returned to draft — it is still ready for review"; fi
  fi
  if _task_label_exists "$repo" "$label"; then
    gh issue edit "$num" -R "$repo" --add-label "$label" >/dev/null 2>&1 \
      || echo "  $repo#$num: the \`$label\` label could not be added"
  fi
  pr_line=""
  [ -z "$pr" ] || pr_line="- the work so far: #$pr (draft), on \`$head\`"
  body="$(printf '%s\n' \
    "⏸️ Parked by the operator ($actor) — set aside, not abandoned." \
    "" \
    "It stays claimed by @$ME and reserved for it: no other member takes it, and it is not stalled. @$ME takes other work meanwhile; \`crew unpark $box $repo#$num\` makes this its next work, resumed from its handoff note." \
    "" \
    "$pr_line" \
    "$(_task_saved_text "$saved")")"
  "$BIN_DIR/post-once.sh" "$repo" "$num" "$body" >/dev/null 2>&1 \
    || echo "  $repo#$num: the park comment could not be posted"
  echo "parked $repo#$num"
}

# task_order_cancel REPO NUM ACTOR BOX — hand the claim back to the board: its
# work saved, its pull request returned to draft and left open (the engine
# closes no PR; this member never resumes it — task_cancelled_unclaimed), the
# handoff note on the issue, and the issue back
# to LABEL_READY with this member unassigned. The hand-back is LAST, so a
# failure anywhere before it leaves the claim this member's and the order
# standing; every write before it is idempotent, so the retry repeats nothing.
task_order_cancel() {
  local repo="$1" num="$2" actor="$3" pr="" draft="" head="" saved note body pr_line label="${LABEL_PARKED:-parked}"
  read -r pr draft head <<<"$(_task_pr "$repo" "$num")"
  saved="$(_task_save_work "$repo" "$num")" || true
  [ -z "$saved" ] || printf '%s\n' "$saved" | sed 's/^/  /'
  note="$(_task_handoff_text "$repo" "$pr")"
  pr_line=""
  [ -z "$pr" ] || pr_line="- @$ME's work so far: #$pr (draft, on \`$head\`) — @$ME leaves it alone now; continue from its branch, then close it"
  body="$(printf '%s\n' \
    "⏹️ Cancelled by the operator ($actor): this goes back to \`${LABEL_READY:-ready}\` for another member to take." \
    "" \
    "$pr_line" \
    "$(_task_saved_text "$saved")" \
    "" \
    "### Handoff note" \
    "" \
    "$note")"
  if [ -n "$pr" ]; then
    if [ "$draft" = false ]; then
      if _task_redraft "$repo" "$pr"; then echo "  $repo#$pr: returned to draft"
      else echo "  $repo#$pr: could NOT be returned to draft — the claim stays @$ME's; the order is retried"; return 1; fi
    fi
    "$BIN_DIR/post-once.sh" "$repo" "$pr" "Cancelled by the operator ($actor): the claim on #$num went back to \`${LABEL_READY:-ready}\`. @$ME leaves this draft alone now; whoever takes #$num continues from this branch and closes it. The handoff note is on #$num." >/dev/null 2>&1 || true
  fi
  "$BIN_DIR/post-once.sh" "$repo" "$num" "$body" >/dev/null 2>&1 \
    || { echo "  $repo#$num: the handoff note could not be posted — the claim stays @$ME's; the order is retried"; return 1; }
  if _task_issue_has_label "$repo" "$num" "$label"; then
    gh issue edit "$num" -R "$repo" --remove-label "$label" >/dev/null 2>&1 || true
  fi
  if ! gh issue edit "$num" -R "$repo" --remove-assignee "$ME" --remove-label "${LABEL_CLAIMED:-claimed}" \
      --add-label "${LABEL_READY:-ready}" >/dev/null 2>&1; then
    echo "  $repo#$num: could NOT be handed back — still claimed by @$ME; the order is retried"
    return 1
  fi
  printf '%s#%s %s\n' "$repo" "$num" "$(date +%s)" >>"$DUTY_DIR/.cancelled"
  echo "cancelled $repo#$num — back to ${LABEL_READY:-ready}"
}

# task_order_unpark REPO NUM ACTOR BOX — the board half of an unpark: the
# `parked` label off, and one comment. Best effort: the host's record is what
# makes it the next work.
task_order_unpark() {
  local repo="$1" num="$2" actor="$3" label="${LABEL_PARKED:-parked}"
  if _task_issue_has_label "$repo" "$num" "$label"; then
    gh issue edit "$num" -R "$repo" --remove-label "$label" >/dev/null 2>&1 \
      || echo "  $repo#$num: the \`$label\` label could not be removed"
  fi
  "$BIN_DIR/post-once.sh" "$repo" "$num" "▶️ Unparked by the operator ($actor): @$ME's next work." >/dev/null 2>&1 \
    || echo "  $repo#$num: the unpark comment could not be posted"
  echo "unparked $repo#$num"
}

# task_order_stop_run — the hard stop: every process holding the duty lock (the
# run, and the session it started, which inherits the lock) is sent TERM by
# its process group, then KILL past TASK_STOP_GRACE_S. rc 0 once the lock is
# free; the box and its other processes are left alone.
task_order_stop_run() {
  local lock pids pid pgid waited=0 grace="${TASK_STOP_GRACE_S:-20}"
  lock="$(readlink -f "$DUTY_DIR/.duty.lock" 2>/dev/null || printf '%s' "$DUTY_DIR/.duty.lock")"
  _task_lock_pids() {
    local p f
    for p in /proc/[0-9]*; do
      for f in "$p"/fd/*; do
        if [ "$(readlink "$f" 2>/dev/null)" = "$lock" ]; then printf '%s\n' "${p#/proc/}"; break; fi
      done
    done
  }
  flock -n "$lock" true 2>/dev/null && { echo "no run holds the lock"; return 0; }
  pids="$(_task_lock_pids | grep -vx "$$" || true)"
  for pid in $pids; do
    pgid="$(ps -o pgid= -p "$pid" 2>/dev/null | tr -d ' ')"
    if [ -n "$pgid" ] && [ "$pgid" != "$(ps -o pgid= -p $$ 2>/dev/null | tr -d ' ')" ]; then kill -TERM -- "-$pgid" 2>/dev/null || true; fi
    kill -TERM "$pid" 2>/dev/null || true
  done
  while ! flock -n "$lock" true 2>/dev/null; do
    if [ "$waited" -ge "$grace" ]; then
      for pid in $(_task_lock_pids | grep -vx "$$" || true); do kill -KILL "$pid" 2>/dev/null || true; done
      sleep 1
      flock -n "$lock" true 2>/dev/null && break
      echo "the run holding the lock did not end"; return 1
    fi
    sleep 1; waited=$((waited + 1))
  done
  echo "run ended (hard stop)"
}
