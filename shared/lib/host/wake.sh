# shared/lib/host/wake.sh — the host's wake decision (#759).
#
# One board read per repository per tick, on the HOST, joined with the store:
# a box is started only when the board changed since this member last saw it
# AND the change names work the member's roles own AND the member's own
# memory — its ledgers, its breakers, its budgets, all in the store — does not
# already answer it. A box the host does not start spends nothing, which is
# the whole lever: the 2026-08-24 bill was 4,005 sessions on two lanes that
# woke every tick on an unchanged board.
#
# Sourced by cli/crew. Every outside read goes through one of two seams —
# wake_gh (the board) and wake_store (the store) — so the suite drives the
# decision with fixtures and no network. Nothing here starts or stops a box:
# this file DECIDES, cli/crew's tick ACTS, and the two stay apart so a
# decision is testable without a host.
#
# shellcheck shell=bash
# shellcheck disable=SC2016  # jq and GraphQL programs carry their own $vars

wake_gh()    { engine_gh "$@"; }   # the engine's App (#864), engine.sh
wake_store() { store_py "$@"; }

# wake_board_rows REPO — the board as rows, one per open object, or nothing
# and 1 when any read failed (an unreadable board is "no change": the next
# tick reads again, and nothing starts on a guess).
#   I <num> <updatedAt> <labels,csv|-> <assignees,csv|->
#   P <num> <updatedAt> <author> <draft 0|1> <requested,csv|-> <conflict|ok|unknown> <red|ok> <labels,csv|-> <closes|-> <review-ci|-> <head|-> <review|->
# The PR's own labels and the first issue its body closes ride last (#936):
# the scheduler reads a PR's priority off them at no extra call.
# A PR's merge state and whether its checks are red ride its row (#763
# round 6): a rebase owed (main moved, the PR conflicts) or a head gone red
# changes no `updatedAt`, so without them the board would not move for the
# builder. The checks are red or not — pending and green are the same answer
# for the builder, and a board moving on every check that completes woke
# triage's coarse reason for nothing (#763 round 7). `unknown` is GitHub
# still computing; the host tick reads it as the PR's last known state
# (cli/crew tick_merge_settle), so a recompute after main moves flaps nothing.
# The last column is the CI gate's (#981): on a ready PR, the head's CI
# graded as the boxes' gate grades it (ready-ci.jq, as near as the rollup
# can: housekeeping dropped, the newest entry per check, a cancelled one only
# where nothing else ran) — red | pending | notrun | green, and `none` once a
# notrun head is older than the gate's grace (READY_CI_GRACE_SECONDS, from
# the PR's updatedAt: never before the box's own grace ran out); `-` on a
# draft, so a draft's CI moves no board. CI finishing, and a grace running
# out, change no `updatedAt`: this is what wakes a builder or a reviewer
# that stopped while its gate held a request for CI.
# The head rides after it (#981): the host's merge cache keeps it, so the
# sentinel can tell a CI gate's stuck alert from a PR whose head moved on.
# The review state rides last (#1061): the newest review of any kind, as
# `<state>@<submittedAt>` (approved, changes_requested, commented), with a
# trailing `!` while an author's latest opinionated review (one per author,
# APPROVED or CHANGES_REQUESTED — latestOpinionatedReviews' rule, never
# reviewDecision) requests changes at the current head: commits are owed. `-`
# with no review. A review moves the PR's reason context (wake_reason_ctx), so
# a builder asleep awaiting review wakes for it and not for a label.
#   D <num> <updatedAt>
# The pull-request read takes at most WAKE_PR_LIMIT open PRs.
WAKE_PR_LIMIT="${WAKE_PR_LIMIT:-100}"
wake_board_rows() {
  local repo="$1" owner name issues prs discs err
  owner="${repo%%/*}"; name="${repo#*/}"
  # A read that fails says which and why on stderr (the tick prints it):
  # "board unreadable" alone hid a missing App permission (#876).
  err="$(mktemp)"
  issues="$(wake_gh issue list -R "$repo" --state open --limit 200 \
    --json number,updatedAt,labels,assignees \
    --jq '.[] | "I \(.number) \(.updatedAt) \(([.labels[].name] | join(",")) | if . == "" then "-" else . end) \(([.assignees[].login] | join(",")) | if . == "" then "-" else . end)"' 2>"$err")" \
    || { wake_read_failed issues "$err"; return 1; }
  prs="$(wake_gh pr list -R "$repo" --state open --limit "$WAKE_PR_LIMIT" \
    --json number,updatedAt,author,isDraft,reviewRequests,mergeable,statusCheckRollup,labels,body,headRefOid,reviews \
    --jq '.[] | "P \(.number) \(.updatedAt) \(.author.login // "-") \(if .isDraft then 1 else 0 end) \(([.reviewRequests[]?.login // .reviewRequests[]?.name // empty] | join(",")) | if . == "" then "-" else . end) \(if .mergeable == "CONFLICTING" then "conflict" elif .mergeable == "MERGEABLE" then "ok" else "unknown" end) \([.statusCheckRollup[]? | ((.conclusion // .state // "") | ascii_upcase)] as $c | if any($c[]; . == "FAILURE" or . == "ERROR" or . == "CANCELLED" or . == "TIMED_OUT" or . == "ACTION_REQUIRED" or . == "STARTUP_FAILURE") then "red" else "ok" end) \(([.labels[]?.name] | join(",")) | if . == "" then "-" else . end) \((.body // "") | (first(capture("(?i)\\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\\s+#(?<n>[0-9]+)")) | .n) // "-") \(if .isDraft then "-" else ([.statusCheckRollup[]? | select((.workflowName // "") != "housekeeping") | {k: ((.workflowName // "") + "/" + (.name // .context // "")), s: ((.status // "") | ascii_upcase), c: ((.conclusion // .state // "") | ascii_upcase), t: (.startedAt // "~")}] | group_by(.k) | map((map(select(.c != "CANCELLED")) | if length > 0 then . else null end) as $nc | ($nc // .) | max_by(.t) | if (.c == "" and .s != "COMPLETED") or .c == "PENDING" or .c == "EXPECTED" then "pending" elif .c == "SUCCESS" then "green" elif .c == "SKIPPED" or .c == "NEUTRAL" then "notrun" else "red" end) | if index("red") != null then "red" elif index("pending") != null then "pending" elif index("green") != null then "green" else "notrun" end) as $g | if $g == "notrun" and (now - (.updatedAt | try fromdateiso8601 catch now)) >= '"${READY_CI_GRACE_SECONDS:-900}"' then "none" else $g end end) \(.headRefOid // "-") \(.headRefOid as $h | [.reviews[]? | select(.state == "APPROVED" or .state == "CHANGES_REQUESTED" or .state == "COMMENTED")] | sort_by(.submittedAt // "") as $rv | if ($rv | length) == 0 then "-" else (($rv | last | ((.state | ascii_downcase) + "@" + (.submittedAt // "-"))) + (if any($rv | map(select(.state != "COMMENTED")) | group_by(.author.login // "") | map(max_by(.submittedAt // ""))[]; .state == "CHANGES_REQUESTED" and (.commit.oid // $h) == $h) then "!" else "" end)) end)"' 2>"$err")" \
    || { wake_read_failed "pull requests" "$err"; return 1; }
  discs="$(wake_gh api graphql -f owner="$owner" -f name="$name" -f query='
    query($owner:String!,$name:String!){ repository(owner:$owner,name:$name){
      discussions(first:50,states:OPEN){ nodes{ number updatedAt } } } }' \
    --jq '.data.repository.discussions.nodes[] | "D \(.number) \(.updatedAt)"' 2>"$err")" \
    || { wake_read_failed discussions "$err"; return 1; }
  rm -f -- "$err"
  printf '%s\n%s\n%s\n' "$issues" "$prs" "$discs" | sed '/^$/d'
}

# wake_read_failed WHAT ERRFILE — one line on stderr: which read, and the last
# thing gh said (GitHub's own reason). Removes ERRFILE.
wake_read_failed() {
  local why
  why="$(sed '/^[[:space:]]*$/d' "$2" 2>/dev/null | tail -n1 | cut -c1-300)"
  rm -f -- "$2"
  echo "the $1 read failed: ${why:-gh gave no reason}" >&2
}

# wake_digest — one token for a board's rows, so "did anything move" is a
# string compare and the previous reading is one short file per repo.
wake_digest() { sha256sum | cut -c1-16; }

# wake_reasons ROLES LOGIN REPO ROWS — the work this member's roles own on
# this board, one reason per line, as `kind#repo#num <updatedAt>` (the
# timestamp is what the ledger veto compares). Role rules, deliberately
# coarse — the box's own tick does the precise detection once it is awake:
#   every role  attention#…  an issue labelled attention (LABEL_ATTENTION)
#                            assigned to me
#   builder     ready#…      a ready issue nobody is assigned to
#               pr#…         an open pull request of mine (a round may be owed)
#   reviewer    review#…     a pull request requesting my review
#   triage      triage#…     an untriaged issue: needs-triage, or no queue label
#                            and not an epic (the stray LABELS.md forbids) —
#                            precise, so the ledger veto and the idle set-aside
#                            both read it by item (#763 round 3)
#               board#REPO   anything at all moved (a discussion, a comment —
#                            triage's other signals read the whole board)
wake_reasons() {
  local roles="$1" login="$2" repo="$3" rows="$4"
  local kind num ts a b c _merge _ci
  while read -r kind num ts a b c _merge _ci; do
    [ -n "$kind" ] || continue
    case "$kind" in
      I)
        case ",$a," in *",${LABEL_ATTENTION:-attention},"*) case ",$b," in *",$login,"*) [ -n "$login" ] && echo "attention#$repo#$num $ts" ;; esac ;; esac
        case " $roles " in *" builder "*)
          # `blocked` wins over `ready` (#937): an issue that carries both is
          # not work, and a builder is never woken for it.
          case ",$a," in *",${LABEL_BLOCKED:-blocked},"*) ;; *",${LABEL_READY:-ready},"*) [ "$b" = - ] && echo "ready#$repo#$num $ts" ;; esac ;;
        esac
        case " $roles " in *" triage "*)
          wake_untriaged "$a" && echo "triage#$repo#$num $ts" ;;
        esac
        # The mechanic (#942): a diagnosis that needs action and has no remedy.
        case " $roles " in *" mechanic "*)
          case ",$a," in *",remedied,"*) ;; *",needs-action,"*) echo "remedy#$repo#$num $ts" ;; esac ;;
        esac
        # The planner (#938): an escalation anywhere, and every move in its own
        # repository (WAKE_PLANNER_HOME) — a request, an approved proposal.
        case " $roles " in *" planner "*)
          if [ "$repo" = "${WAKE_PLANNER_HOME:-}" ]; then
            case ",$a," in *",decision,"*) ;; *) echo "log#$repo#$num $ts" ;; esac
          else
            case ",$a," in *",${LABEL_CROSS_REPO:-cross-repo},"*) echo "escalation#$repo#$num $ts" ;; esac
          fi ;;
        esac ;;
      P)
        case " $roles " in *" builder "*)
          [ -n "$login" ] && [ "$a" = "$login" ] && echo "pr#$repo#$num $ts" ;;
        esac
        # A draft is never reviewed (#981), so it wakes no reviewer. The
        # check column is NOT read here: it is coarse (any failed generation
        # of any check, housekeeping's included), so a head whose cancelled
        # run was superseded by a green one reads `red` and would strand the
        # request. The box's pickup gate (duty-review.sh) grades the head
        # with ready-ci.jq and holds a red, pending or not-yet-run one.
        case " $roles " in *" reviewer "*)
          [ -n "$login" ] && [ "$b" = 0 ] \
            && case ",$c," in *",$login,"*) echo "review#$repo#$num $ts" ;; esac ;;
        esac ;;
    esac
  done <<<"$rows"
  case " $roles " in *" triage "*) [ -n "$rows" ] && echo "board#$repo -" ;; esac
  return 0
}

# wake_reason_ctx LOGIN ROWS REASON — what else a reason's answer rests on,
# beside its timestamp, as one token: the host's `passed` set-aside
# (cli/crew tick_passed) holds a reason only while this is unchanged (#763
# round 6). A `pr#` rests on the PR's merge state and checks — a rebase owed
# or a red head is new work at the same `updatedAt`, and on the CI gate's
# grade when the PR is ready (#981: its gate holds the panel request until
# CI settles), and on its review state (#1061: a review posted is new work
# at any `updatedAt`). A `review#` rests on that grade alone. A `ready#` rests on the
# member's own open PRs on that board: the builder passes on a ready issue
# because a PR holds its slot, and that PR merging or closing frees it. Every
# other reason rests on nothing more: `-`.
wake_reason_ctx() {
  local login="$1" rows="$2" reason="$3" kind item num
  kind="${reason%%#*}"; item="${reason#*#}"; num="${item##*#}"
  case "$kind" in
    pr) awk -v n="$num" '$1 == "P" && $2 == n { print ($7 == "" ? "-" : $7) "/" ($8 == "" ? "-" : $8) (($11 == "" || $11 == "-") ? "" : "/" $11) (($13 == "" || $13 == "-") ? "" : "/" $13); f = 1 } END { if (!f) print "-" }' <<<"$rows" ;;
    # A review request rests on the head's CI as the gate grades it (#981):
    # the box holds it until CI ran and passed, so a grade change is a new
    # reason, never one already passed.
    review) awk -v n="$num" '$1 == "P" && $2 == n { print ($11 == "" ? "-" : $11); f = 1 } END { if (!f) print "-" }' <<<"$rows" ;;
    ready) awk -v me="$login" '$1 == "P" && me != "" && $4 == me { printf "%s%s", (n++ ? "," : ""), $2 } END { print (n ? "" : "-") }' <<<"$rows" ;;
    *) echo - ;;
  esac
}

# wake_untriaged LABELS — is an issue carrying these labels (csv, `-` for none)
# triage's own work? needs-triage is; so is a stray — an open issue with none
# of the queue labels and not an epic, the state LABELS.md forbids and
# duty-triage.sh's signal (b) wakes a session for. The names are the conf's
# (fleet.defaults.conf), read with the same defaults the engine ships.
wake_untriaged() {
  local l=",$1,"
  case "$l" in *",${LABEL_NEEDS_TRIAGE:-needs-triage},"*) return 0 ;; esac
  case "$l" in
    *",${LABEL_READY:-ready},"*|*",${LABEL_CLAIMED:-claimed},"*|*",${LABEL_BLOCKED:-blocked},"*|*",${LABEL_EPIC:-epic},"*) return 1 ;;
  esac
  return 0
}

# wake_ledger_seen BOX ITEM TS — has this member already handled ITEM
# (repo#num) at or past TS? Read from every ledger the store holds for the
# box — the engine's seen-ledgers are `id ts` rows and ids are `repo#num` —
# and, for a RUNNING box, from the ledgers the tick read live off the box in
# WAKE_LEDGER_LIVE: the store's copy is as old as the last drain or floor
# poll, and a running triage box on a busy board would otherwise carry an
# unvetoed `triage#` for an issue its session already left for a person,
# woken every tick and never idle-stopped (#763 round 4).
wake_ledger_seen() {
  local box="$1" item="$2" ts="$3" id seen_ts
  while read -r id seen_ts; do
    [ "$id" = "$item" ] || continue
    [ "$seen_ts" \< "$ts" ] || return 0
  done < <(wake_store ledger --box "$box" 2>/dev/null; [ -z "${WAKE_LEDGER_LIVE:-}" ] || printf '%s\n' "$WAKE_LEDGER_LIVE")
  return 1
}

# wake_breaker_tripped BOX KIND — the lane's terminal breaker, from the store.
wake_breaker_tripped() {
  local status
  status="$(wake_store state --box "$1" --name ".session-terminal.$2" 2>/dev/null | head -1 | cut -f2)"
  [ "$status" = tripped ]
}

# wake_budget_exhausted BOX KIND — sessions of this kind in the window, from
# the store, against the ceiling the role conf declares (BUDGET_SESSIONS_<KIND>
# with the kind folded as the engine folds it). No ceiling, no veto.
wake_budget_exhausted() {
  local box="$1" kind="$2" suffix var ceiling window n
  suffix="${kind//[^[:alnum:]]/_}"; suffix="${suffix^^}"
  var="BUDGET_SESSIONS_$suffix"; ceiling="${!var:-0}"
  case "$ceiling" in ''|*[!0-9]*|0) return 1 ;; esac
  window="${BUDGET_WINDOW:-86400}"
  n="$(wake_store sessions-count --box "$box" --kind "$kind" --since "$((window / 3600))h" 2>/dev/null)"
  case "$n" in ''|*[!0-9]*) return 1 ;; esac
  [ "$n" -ge "$ceiling" ]
}

# wake_veto BOX REASONS [STATE] — the reasons that survive the member's own memory,
# one per line, plus `veto:<reason>:<why>` lines for the dropped ones (the
# tick logs those: a veto that is silent is a wake that is missing).
wake_veto() {
  local box="$1" reasons="$2" state="${3:-running}" reason ts kind item lane
  while read -r reason ts; do
    [ -n "$reason" ] || continue
    kind="${reason%%#*}"; item="${reason#*#}"
    # A due wait is answered by the RESUME session, so it is vetoed by that
    # lane's budget: a wait the budget refused would otherwise wake the box
    # every tick until the window rolls.
    case "$kind" in attention) lane=attention ;; ready|pr|closed|comment) lane=build ;; review) lane=review ;; board) lane=triage ;; wait) lane=resume ;; escalation|log) lane=planner ;; finding) lane=sentinel ;; remedy) lane=mechanic ;; *) lane="$kind" ;; esac
    if [ "$kind" != board ] && [ "$ts" != - ] && wake_ledger_seen "$box" "$item" "$ts"; then
      echo "veto:$reason:seen"; continue
    fi
    # The store's copy of a tripped breaker is read only while the box runs:
    # only the box's own gate can clear it (a probe, a trial dispatch), so a
    # stopped box is started for the work and its gate decides — otherwise a
    # breaker frozen in the store would keep the lane off forever.
    if [ "$state" = running ] && wake_breaker_tripped "$box" "$lane"; then echo "veto:$reason:breaker-$lane"; continue; fi
    if wake_budget_exhausted "$box" "$lane"; then echo "veto:$reason:budget-$lane"; continue; fi
    echo "$reason $ts"
  done <<<"$reasons"
}

# wake_states BOX PREFIX — `name<TAB>first line` of the member's state files
# under PREFIX. A RUNNING box's are read live by the tick (WAKE_STATES_LIVE,
# with WAKE_STATES_LIVE_READ=1 when the read answered): the store drops a file
# only on a full pull, so a wait the box already resumed, or a cut it already
# made, would stand in the store's copy past due — a reason every tick, and
# the box never idle-stopped (#763 round 5). Otherwise the store's copy.
wake_states() {
  if [ -n "${WAKE_STATES_LIVE_READ:-}" ]; then
    [ -z "${WAKE_STATES_LIVE:-}" ] || printf '%s\n' "$WAKE_STATES_LIVE" | awk -F'\t' -v p="$2" 'index($1, p) == 1'
  else
    wake_store states --box "$1" --prefix "$2"
  fi
}

# wake_live_states_sh — the read the tick runs on a running box for
# wake_states: every `.wait-*` and `.release-due-*`, one `name<TAB>line` each.
wake_live_states_sh() {
  # shellcheck disable=SC2016  # expanded in the box, not here
  printf '%s' 'cd ~/duty 2>/dev/null || exit 0; for f in .wait-* .release-due-*; do [ -f "$f" ] || continue; printf "%s\t%s\n" "$f" "$(head -n1 "$f")"; done'
}

# wake_wait_reasons BOX — parked waits the member left (park-until.sh), read
# from the store while the box sleeps: one whose checks have concluded is a
# reason of its own, `wait#repo#num`, never ledger-vetoed (the member parked
# it on purpose). A wait still pending costs one read and no wake.
wake_wait_reasons() {
  local box="$1" name content wrepo num head _at pending
  while IFS=$'\t' read -r name content; do
    case "$name" in .wait-*) ;; *) continue ;; esac
    read -r wrepo num head _at <<<"$content"
    { [ -n "$wrepo" ] && [ -n "$num" ]; } || continue
    pending="$(wake_gh pr view "$num" -R "$wrepo" --json headRefOid,statusCheckRollup 2>/dev/null \
      | jq -r --arg head "$head" 'if (.headRefOid // "") != $head then 0 else ([.statusCheckRollup[]? | select((.conclusion // "") == "" and ((.status // "") == "QUEUED" or (.status // "") == "IN_PROGRESS" or (.status // "") == "PENDING" or (.status // "") == "WAITING" or (.status // "") == "REQUESTED" or (.status // "") == "EXPECTED" or (.state // "") == "PENDING" or (.state // "") == "EXPECTED"))] | length) end' 2>/dev/null)"
    [ "$pending" = 0 ] && echo "wait#$wrepo#$num -"
  done < <(wake_states "$box" .wait- 2>/dev/null)
  return 0
}

# wake_release_reasons BOX — a cut the member deferred for main to go quiet
# (duty-release.sh writes `.release-due-<slug>` as `repo <epoch>`), read from
# the store while the box sleeps: due is a reason of its own, `release#repo`,
# never ledger-vetoed (the member deferred it on purpose). Not yet due costs
# nothing and wakes nothing.
wake_release_reasons() {
  local box="$1" name content rrepo due now
  now="$(date +%s)"
  while IFS=$'\t' read -r name content; do
    case "$name" in .release-due-*) ;; *) continue ;; esac
    read -r rrepo due <<<"$content"
    { [ -n "$rrepo" ] && [ -n "$due" ]; } || continue
    case "$due" in *[!0-9]*|'') continue ;; esac
    [ "$now" -ge "$due" ] && echo "release#$rrepo -"
  done < <(wake_states "$box" .release-due- 2>/dev/null)
  return 0
}

# wake_why REASONS — the `why=` token the box's SESSION END lines will carry:
# the surviving reasons' names, comma-joined, one token.
wake_why() {
  printf '%s\n' "$1" | grep -v '^veto:' | awk 'NF {print $1}' | paste -sd, - | tr -d ' '
}

# --- asleep awaiting review (#1061) -------------------------------------------
# A builder whose one PR waits on its reviewers is stopped by the idle stop
# like any member (cli/crew tick_run); these name that sleep and keep it quiet
# until the PR needs the builder again. The record is
# `<config>/store/in-review/<member>`: `<repo>#<pr> <slept-at> <closes|-> <ctx>`,
# written at the idle stop when the PR qualifies (wake_review_note), read by
# the floor as the unit's `reason`, and dropped once the box runs again. The
# board is the tick's own (ROWS, cli/crew tick_run's), so the record costs no
# read; a sleeper costs one comments read a tick (wake_review_commented).
wake_review_file() { printf '%s/store/in-review/%s' "$CONFIG_DIR" "$1"; }

# wake_review_needs_human LOGIN REPO CLOSES — rc 0 when the member waits on a
# person instead (#898's record, LABEL_NEEDS_HUMAN): an issue assigned to it,
# or the issue its PR closes, carries the label.
wake_review_needs_human() {
  local repo
  for repo in "${!ROWS[@]}"; do
    awk -v me="$1" -v l="${LABEL_NEEDS_HUMAN:-state:needs-human}" -v r="$repo" -v cr="$2" -v c="$3" '
      $1 == "I" && index("," $4 ",", "," l ",") && (index("," $5 ",", "," me ",") || (r == cr && $2 == c)) { f = 1 }
      END { exit !f }' <<<"${ROWS[$repo]}" && return 0
  done
  return 1
}

# wake_review_pr BOX LOGIN — `<repo>#<pr> <closes|-> <ctx>` when the member
# may sleep awaiting review, nothing otherwise: exactly one open PR of its
# own on the boards read, not a draft, not conflicting, no changes owed on its
# head (the review column's `!`), its CI gate green — or pending with a wait
# parked on that PR (park-until.sh's `.wait-*`) — and no item of its waiting
# on a person. The idle guards are the caller's.
wake_review_pr() {
  local box="$1" login="$2" repo hits="" line n=0 num draft merge closes gate rv
  [ -n "$login" ] || return 0
  for repo in "${!ROWS[@]}"; do
    while IFS= read -r line; do
      [ -n "$line" ] || continue
      hits="$repo $line"; n=$((n + 1))
    done < <(awk -v me="$login" '$1 == "P" && $4 == me' <<<"${ROWS[$repo]}")
  done
  [ "$n" -eq 1 ] || return 0
  read -r repo _ num _ _ draft _ merge _ _ closes gate _ rv <<<"$hits"
  { [ "$draft" = 0 ] && [ "$merge" != conflict ]; } || return 0
  case "${rv:--}" in *'!') return 0 ;; esac
  case "${gate:-}" in
    green) ;;
    pending)
      wake_states "$box" .wait- 2>/dev/null | awk -F'\t' -v r="$repo" -v n="$num" '
        { split($2, w, " "); if (w[1] == r && w[2] == n) f = 1 } END { exit !f }' || return 0 ;;
    *) return 0 ;;
  esac
  ! wake_review_needs_human "$login" "$repo" "${closes:--}" || return 0
  printf '%s#%s %s %s\n' "$repo" "$num" "${closes:--}" "$(wake_reason_ctx "$login" "${ROWS[$repo]}" "pr#$repo#$num")"
}

# wake_review_note BOX LOGIN ROLES — at the idle stop: the record written when
# a builder's PR qualifies (wake_review_pr), removed otherwise.
wake_review_note() {
  local f pr="" ref closes ctx
  f="$(wake_review_file "$1")"
  case " $3 " in *" builder "*) pr="$(wake_review_pr "$1" "$2")" ;; esac
  if [ -z "$pr" ]; then rm -f "$f"; return 0; fi
  read -r ref closes ctx <<<"$pr"
  mkdir -p "${f%/*}" && printf '%s %s %s %s\n' "$ref" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$closes" "$ctx" >"$f"
}

# wake_review_bots LOGIN — the logins whose comments never wake a sleeper,
# lowercased, space-separated: the member's own, the fleet's declared bench
# and triage (FLEET_BENCH, FLEET_TRIAGE) and every roster member's login as
# the store holds it. The engine's App and other Apps are GitHub's `Bot`
# type, and an account named as one (`…[bot]`, a `bot` word) is a bot too:
# wake_review_commented reads those off the comment itself.
wake_review_bots() {
  local box
  {
    printf '%s\n' "$1"
    if declare -F tick_conf_value >/dev/null; then tick_conf_value FLEET_BENCH; tick_conf_value FLEET_TRIAGE; fi
    if declare -F read_roster >/dev/null; then
      while read -r box _; do
        [ -z "$box" ] || wake_store state --box "$box" --name .identity 2>/dev/null | head -1
      done < <(read_roster)
    fi
  } | sed 's/[[:space:],]\+/\n/g' | awk 'NF' | tr '[:upper:]' '[:lower:]' | sort -u | paste -sd' ' -
}

# wake_review_commented REPO PR CLOSES SINCE LOGIN — rc 0 when a person (a
# GitHub `User`, not a bot account: wake_review_bots) commented on the PR or
# on the issue it closes after SINCE. One read, both threads.
wake_review_commented() {
  local repo="$1" num="$2" closes="$3" since="$4" q nodes='comments(last:50){nodes{createdAt author{__typename login}}}'
  q="query(\$owner:String!,\$name:String!,\$pr:Int!){repository(owner:\$owner,name:\$name){pr:pullRequest(number:\$pr){$nodes}"
  case "$closes" in ''|-|*[!0-9]*) ;; *) q="$q issue:issue(number:$closes){$nodes}" ;; esac
  wake_gh api graphql -f owner="${repo%%/*}" -f name="${repo#*/}" -F pr="$num" -f query="$q}}" 2>/dev/null \
    | jq -e --arg since "$since" --arg bots " $(wake_review_bots "$5") " '
        [.data.repository.pr.comments.nodes[]?, .data.repository.issue.comments.nodes[]?]
        | any(.[]; (.createdAt // "") > $since and (.author.__typename // "") == "User"
              and ((.author.login // "") | ascii_downcase) as $l
              | $l != "" and ($l | test("\\[bot\\]$|(^|[-_])bot([-_]|$)") | not)
                and ($bots | contains(" " + $l + " ") | not))' >/dev/null 2>&1
}

# wake_review_reasons BOX STATE LOGIN DRY — the reasons a member asleep
# awaiting review has beside its board's: `closed#<repo>#<pr>` once the PR is
# off the open list (merged or closed: it cleans up and takes the next issue,
# ready or not), and `comment#<repo>#<pr>` for a person's comment since it
# slept. Neither carries a timestamp, so no ledger and no set-aside answers
# them. A sleeper whose item now waits on a person reads none of them (its
# record goes in wake_review_filter). A RUNNING member's record goes, and its idle count with it
# (once, as the record goes): a woken sleeper earns a full dwell before it
# sleeps again. A board not read this tick says nothing.
wake_review_reasons() {
  local f ref since closes repo num rows
  f="$(wake_review_file "$1")"
  [ -f "$f" ] || return 0
  if [ "$2" = running ]; then
    [ "${4:-0}" = 1 ] || { bxn "$1" 'printf "0\n" >~/duty/.idle-ticks' >/dev/null 2>&1 || true; rm -f "$f"; }
    return 0
  fi
  read -r ref since closes _ <"$f" || return 0
  repo="${ref%#*}"; num="${ref##*#}"
  [ -n "${ROWS[$repo]+x}" ] || return 0
  rows="${ROWS[$repo]}"
  if ! awk -v n="$num" '$1 == "P" && $2 == n { f = 1 } END { exit !f }' <<<"$rows"; then
    # A read that hit WAKE_PR_LIMIT may have left it out: nothing assumed.
    [ "$(grep -c '^P ' <<<"$rows")" -ge "${WAKE_PR_LIMIT:-100}" ] || echo "closed#$ref -"
    return 0
  fi
  wake_review_needs_human "$3" "$repo" "$closes" && return 0
  if wake_review_commented "$repo" "$num" "$closes" "$since" "$3"; then echo "comment#$ref -"; fi
  return 0
}

# wake_review_filter BOX STATE LOGIN DRY — stdin's surviving reasons, with the
# sleeper's own `pr#` turned into `veto:pr#…:in-review` while its context is
# the one it slept on: a label, a bot's comment or any other bare `updatedAt`
# move costs no boot. A review, the gate, a conflict move the context and wake.
# A sleeper whose item now waits on a person sleeps on, plainly: the record
# goes once this tick's reasons are read.
wake_review_filter() {
  local f ref closes ctx line
  f="$(wake_review_file "$1")"
  if [ "$2" = running ] || [ ! -f "$f" ]; then cat; return 0; fi
  read -r ref _ closes ctx <"$f"
  while IFS= read -r line; do
    if [ "${line%% *}" = "pr#$ref" ] && [ "$(wake_reason_ctx "$3" "${ROWS[${ref%#*}]:-}" "pr#$ref")" = "$ctx" ]; then
      echo "veto:pr#$ref:in-review"; continue
    fi
    printf '%s\n' "$line"
  done
  [ "${4:-0}" = 1 ] || [ -z "${ROWS[${ref%#*}]+x}" ] || ! wake_review_needs_human "$3" "${ref%#*}" "$closes" || rm -f "$f"
}

# wake_operator_probe_sh — the shell drain_probe runs first in the box: an
# operator's session from the floor (floor/actions.py MESSAGE_SH) runs outside
# the duty's lock and holds `~/duty/.operator-session.<tok>` with its pid
# while it runs. A live one reads busy; one whose process is gone is removed.
wake_operator_probe_sh() {
  # shellcheck disable=SC2016  # expanded in the box, not here
  printf '%s' 'for m in "$HOME"/duty/.operator-session.*; do [ -f "$m" ] || continue; if kill -0 "$(head -n1 "$m" 2>/dev/null)" 2>/dev/null; then printf "busy -1\n"; exit 0; fi; rm -f "$m"; done'
}
