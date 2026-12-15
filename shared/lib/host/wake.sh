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
#   P <num> <updatedAt> <author> <draft 0|1> <requested,csv|-> <conflict|ok|unknown> <red|ok> <labels,csv|-> <closes|-> <review-ci|-> <head|-> <review|?|-> <refs|->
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
# The review state rides after it (#1061), from wake_board_rows' GraphQL
# read (wake_review_token_def): the newest review that asks something of the
# author — CHANGES_REQUESTED from anyone, COMMENTED from a person or the
# fleet's own panel, never an approval, an outside App's or the author's own
# — as `<state>@<submittedAt>`, or `-`; with a trailing `!` while a reviewer's
# latest opinionated review (latestOpinionatedReviews, never reviewDecision)
# requests changes at the current head: commits are owed. `?` when that read
# did not cover the PR. A review moves the PR's reason context
# (wake_reason_ctx), so a builder asleep awaiting review wakes for it and not
# for a label. The first issue its body `Refs` rides last: the claimed issue's
# last fallback (wake_review_issue).
#   D <num> <updatedAt>
# wake_pr_row_jq — the jq program that makes `P` rows of a `gh pr list
# --json` array (wake_board_rows): also the sleeper's direct read of its own
# PR (wake_review_direct, #1061), so both grade a PR the same way. The review
# column is `?` here: wake_board_rows fills it from its GraphQL read.
wake_pr_row_jq() {
  printf '%s' '.[] | "P \(.number) \(.updatedAt) \(.author.login // "-") \(if .isDraft then 1 else 0 end) \(([.reviewRequests[]?.login // .reviewRequests[]?.name // empty] | join(",")) | if . == "" then "-" else . end) \(if .mergeable == "CONFLICTING" then "conflict" elif .mergeable == "MERGEABLE" then "ok" else "unknown" end) \([.statusCheckRollup[]? | ((.conclusion // .state // "") | ascii_upcase)] as $c | if any($c[]; . == "FAILURE" or . == "ERROR" or . == "CANCELLED" or . == "TIMED_OUT" or . == "ACTION_REQUIRED" or . == "STARTUP_FAILURE") then "red" else "ok" end) \(([.labels[]?.name] | join(",")) | if . == "" then "-" else . end) \((.body // "") | (first(capture("(?i)\\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\\s+#(?<n>[0-9]+)")) | .n) // "-") \(if .isDraft then "-" else ([.statusCheckRollup[]? | select((.workflowName // "") != "housekeeping") | {k: ((.workflowName // "") + "/" + (.name // .context // "")), s: ((.status // "") | ascii_upcase), c: ((.conclusion // .state // "") | ascii_upcase), t: (.startedAt // "~")}] | group_by(.k) | map((map(select(.c != "CANCELLED")) | if length > 0 then . else null end) as $nc | ($nc // .) | max_by(.t) | if (.c == "" and .s != "COMPLETED") or .c == "PENDING" or .c == "EXPECTED" then "pending" elif .c == "SUCCESS" then "green" elif .c == "SKIPPED" or .c == "NEUTRAL" then "notrun" else "red" end) | if index("red") != null then "red" elif index("pending") != null then "pending" elif index("green") != null then "green" else "notrun" end) as $g | if $g == "notrun" and (now - (.updatedAt | try fromdateiso8601 catch now)) >= '"${READY_CI_GRACE_SECONDS:-900}"' then "none" else $g end end) \(.headRefOid // "-") ? \((.body // "") | (first(capture("(?i)(?:^|[^a-z])refs\\s+#(?<n>[0-9]+)")) | .n) // "-")"'
}

# The pull-request read takes at most WAKE_PR_LIMIT open PRs.
WAKE_PR_LIMIT="${WAKE_PR_LIMIT:-100}"
wake_board_rows() {
  local repo="$1" owner name issues prs discs err first
  owner="${repo%%/*}"; name="${repo#*/}"
  # A read that fails says which and why on stderr (the tick prints it):
  # "board unreadable" alone hid a missing App permission (#876).
  err="$(mktemp)"
  issues="$(wake_gh issue list -R "$repo" --state open --limit 200 \
    --json number,updatedAt,labels,assignees \
    --jq '.[] | "I \(.number) \(.updatedAt) \(([.labels[].name] | join(",")) | if . == "" then "-" else . end) \(([.assignees[].login] | join(",")) | if . == "" then "-" else . end)"' 2>"$err")" \
    || { wake_read_failed issues "$err"; return 1; }
  prs="$(wake_gh pr list -R "$repo" --state open --limit "$WAKE_PR_LIMIT" \
    --json number,updatedAt,author,isDraft,reviewRequests,mergeable,statusCheckRollup,labels,body,headRefOid \
    --jq "$(wake_pr_row_jq)" 2>"$err")" \
    || { wake_read_failed "pull requests" "$err"; return 1; }
  # The discussions, and each open PR's review state (#1061) — never the
  # listing's `reviews`: gh builds that `reviews(first: 100)`, the OLDEST
  # hundred, unpaginated, so the column would freeze on a long PR (the very
  # failure duty-builder.sh records for #311). The PRs are the listing's
  # (newest created first, at most 100 here): a PR this read leaves out keeps
  # its `?`, which never sleeps in review.
  first="$WAKE_PR_LIMIT"; [ "$first" -le 100 ] 2>/dev/null || first=100
  discs="$(wake_gh api graphql -f owner="$owner" -f name="$name" -F first="$first" -f query='
    query($owner:String!,$name:String!,$first:Int!){ repository(owner:$owner,name:$name){
      discussions(first:50,states:OPEN){ nodes{ number updatedAt } } '"$(wake_review_conf_field)"'
      pullRequests(first:$first,states:OPEN,orderBy:{field:CREATED_AT,direction:DESC}){ nodes{ number '"$(wake_review_fields)"' } } } }' \
    --jq "$(wake_review_token_def)"' .data.repository | (.object.text // "") as $conf | (.discussions.nodes[] | "D \(.number) \(.updatedAt)"), (.pullRequests.nodes[]? | "R \(.number) \(rvtok($conf))")' 2>"$err")" \
    || { wake_read_failed discussions "$err"; return 1; }
  rm -f -- "$err"
  prs="$(awk -v rv="$(sed -n '/^R /p' <<<"$discs")" '
    BEGIN { n = split(rv, l, "\n"); for (i = 1; i <= n; i++) { split(l[i], f, " "); if (f[2] != "") r[f[2]] = f[3] } }
    $1 == "P" && ($2 in r) { $13 = r[$2] } { print }' <<<"$prs")"
  discs="$(sed '/^R /d' <<<"$discs")"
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
    # lane's budget (and so is a person's comment on a PR asleep in review,
    # #1061: the resume session answers it): a wait the budget refused would
    # otherwise wake the box every tick until the window rolls.
    case "$kind" in attention) lane=attention ;; ready|pr|closed) lane=build ;; review) lane=review ;; board) lane=triage ;; wait|comment) lane=resume ;; escalation|log) lane=planner ;; finding) lane=sentinel ;; remedy) lane=mechanic ;; *) lane="$kind" ;; esac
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
# the surviving reasons' names, comma-joined, one token. A review sleep's
# `comment#` and `closed#` (#1061) ride first: duty.sh keeps only the first
# 200 bytes of it as WAKE_REASON, and the builder reads its `comment#` there,
# so no run of board reasons before it can cut it off (one such token, the
# longest `owner/repo` GitHub allows, is under 160 bytes).
wake_why() {
  printf '%s\n' "$1" | grep -v '^veto:' | awk 'NF { if ($1 ~ /^(comment|closed)#/) print $1; else r[++n] = $1 }
    END { for (i = 1; i <= n; i++) print r[i] }' | paste -sd, - | tr -d ' '
}

# --- asleep awaiting review (#1061) -------------------------------------------
# A builder whose one PR waits on its reviewers is stopped by the idle stop
# like any member (cli/crew tick_run); these name that sleep and keep it quiet
# until the PR needs the builder again. The record is
# `<config>/store/in-review/<member>`: `<repo>#<pr> <since> <issue|-> <ctx>`,
# written at the idle stop when the PR qualifies (wake_review_note), read by
# the floor as the unit's `reason` (a `closed` ctx, the PR merged or closed
# while the wake waits on admission, reads as none), and dropped once the box
# runs again (or the member, or its repository, leaves the fleet). The board is the tick's
# own (ROWS, cli/crew tick_run's), so the record costs no read; a sleeper
# costs its comments read a tick (wake_review_commented), and a sleeper whose
# PR a capped board read left out one direct read more (wake_review_direct).
wake_review_file() { printf '%s/store/in-review/%s' "$CONFIG_DIR" "$1"; }
# wake_review_seen_file BOX — two board reads (TICK_BOARD_AT), a line each
# (wake_review_seen): `since`, the next review sleep's, and `quiet`, the last
# tick that saw the box not working (stopped, or running with an idle count).
wake_review_seen_file() { printf '%s/store/in-review-seen/%s' "$CONFIG_DIR" "$1"; }

# wake_review_forget BOX — the record goes with the member (tasks.sh
# task_forget: an unhire, a box removed).
wake_review_forget() { rm -f -- "$(wake_review_file "$1")" "$(wake_review_seen_file "$1")"; }

# Clock slack, seconds: a comment is read from this long before the record's
# `since`, so a host clock ahead of GitHub's loses none (at worst, one already
# answered wakes once more).
WAKE_REVIEW_SLACK_S="${WAKE_REVIEW_SLACK_S:-120}"

# wake_logins — stdin's logins (any blanks or commas between), lowercased,
# deduplicated, space-separated; anything that is not a login is dropped, so
# the list can ride inside a jq program as a string. Never fails (an empty
# list is no error: cli/crew runs under errexit).
wake_logins() {
  sed 's/[[:space:],]\+/\n/g' | awk '/^[A-Za-z0-9_.-]+(\[bot\])?$/' | tr '[:upper:]' '[:lower:]' | sort -u | paste -sd' ' -
}

# User-type machine accounts whose comments are never a person's. The fleet
# adds its own in fleet.conf: WAKE_IGNORE_LOGINS="login …".
WAKE_IGNORE_LOGINS_DEFAULT="claassistant"

# wake_fleet_logins_load — once per tick (cli/crew tick_run, before the
# boards are read), the logins the review sleep judges authors by, each list
# space-padded:
#   WAKE_FLEET_LOGINS  the fleet's own: every roster member's login as the
#                      store holds it, FLEET_BENCH and FLEET_TRIAGE
#   WAKE_HUMAN         FLEET_HUMAN, whose comment always wakes
#   WAKE_IGNORE        WAKE_IGNORE_LOGINS_DEFAULT and WAKE_IGNORE_LOGINS
#   WAKE_PANEL         FLEET_BENCH, the review panel of every repository the
#                      fleet works when set (conf.sh panel_for_repo); empty,
#                      each repository's labels.conf decides (wake_review_token_def)
# A person who signs in as one of the fleet's own logins speaks as the fleet:
# an accepted limit (FLEET_HUMAN excepted).
wake_fleet_logins_load() {
  local box
  WAKE_FLEET_LOGINS=" $( {
      if declare -F tick_conf_value >/dev/null; then tick_conf_value FLEET_BENCH; tick_conf_value FLEET_TRIAGE; fi
      if declare -F read_roster >/dev/null; then
        while read -r box _; do
          [ -z "$box" ] || wake_store state --box "$box" --name .identity 2>/dev/null | head -1
        done < <(read_roster)
      fi
    } | wake_logins) "
  WAKE_HUMAN="$( { ! declare -F tick_conf_value >/dev/null || tick_conf_value FLEET_HUMAN; } | wake_logins | cut -d' ' -f1)"
  WAKE_IGNORE=" $( { printf '%s\n' "$WAKE_IGNORE_LOGINS_DEFAULT"; ! declare -F tick_conf_value >/dev/null || tick_conf_value WAKE_IGNORE_LOGINS; } | wake_logins) "
  WAKE_PANEL="$( { ! declare -F tick_conf_value >/dev/null || tick_conf_value FLEET_BENCH; } | wake_logins)"
}
wake_fleet_logins() { [ -n "${WAKE_FLEET_LOGINS+x}" ] || wake_fleet_logins_load; }

# wake_review_fields — the GraphQL a PR's review column is made of: the
# newest hundred reviews (a reply in a review thread is a review of its own,
# so a long PR has hundreds; `last`, never the listing's oldest hundred),
# every reviewer's latest opinionated one, each with its author's standing
# (authorAssociation), and the review requests still open.
wake_review_fields() {
  printf '%s' 'author{login} headRefOid reviews(last:100){nodes{state submittedAt authorAssociation author{__typename login}}} latestOpinionatedReviews(first:100){nodes{state authorAssociation author{__typename login} commit{oid}}} reviewRequests(first:50){nodes{requestedReviewer{__typename ... on Actor{login}}}}'
}

# wake_review_conf_field — the GraphQL for a repository's .github/labels.conf
# on its default branch, read beside the board (no read of its own): its
# `panel[<author>]=` and `panel=` lines name the review panel when
# FLEET_BENCH is empty (conf.sh panel_for_repo, the builder's own).
wake_review_conf_field() {
  printf '%s' 'object(expression:"HEAD:.github/labels.conf"){ ... on Blob{ text } }'
}

# wake_review_token_def — jq: `def rvtok($conf)`, a PR node
# (wake_review_fields) to its review column (wake_board_rows), $conf its
# repository's labels.conf text (wake_review_conf_field, or ""): the newest
# review that asks something of the author (CHANGES_REQUESTED or COMMENTED;
# never an approval, which asks nothing — a merge wakes the builder), `!`
# while one at the head requests changes. A review counts (`def rvwho`) from
# FLEET_HUMAN; from one of the fleet's own logins only once its panel's round
# is whole — no review request open to the PR's panel, BUILDER.md's "rounds
# are answered whole", the rule the builder's round_owed keeps
# (head-checks.jq) with the same panel: FLEET_BENCH when set, else the
# repository's `panel[<author>]=` line, then its `panel=` line, else (neither
# says) every fleet login — so a round's first reviews wake nothing, and a
# request left open to a fleet login off the panel holds nothing; and from a
# GitHub `User` who is the repository's owner, a member of the organization
# that owns it or an invited collaborator (OWNER, MEMBER, COLLABORATOR).
# Never the author's own, an ignored machine account's, an outside App's or
# anyone else's (a stranger's review buys no boot). The lists ride as strings
# (wake_logins).
wake_review_token_def() {
  wake_fleet_logins
  printf 'def rvtok($conf): ("%s") as $fleet | ("%s") as $ignore | ("%s") as $human | ("%s") as $bench
    | ((.author.login // "") | ascii_downcase) as $au | (.headRefOid // "") as $h
    | (if $bench != "" then " " + $bench + " "
       else ([($conf // "") | ascii_downcase | split("\\n")[] | select(startswith("panel[" + $au + "]=") or startswith("panel="))]
             | (map(select(startswith("panel[")))[0] // map(select(startswith("panel=")))[0])) as $l
         | if $l == null then $fleet else " " + ($l | sub("^[^=]*="; "") | gsub("[,[:space:]]+"; " ")) + " " end end) as $panel
    | any((.reviewRequests.nodes? // [])[]; ((.requestedReviewer.login? // "") | ascii_downcase) as $l
        | $l != "" and ($panel | index(" " + $l + " ")) != null) as $open
    | def rvwho: ((.author.login // "") | ascii_downcase) as $l
        | if $l == "" or $l == $au then false
          elif $human != "" and $l == $human then true
          elif ($ignore | index(" " + $l + " ")) != null then false
          elif ($fleet | index(" " + $l + " ")) != null then ($open | not)
          else ((.author.__typename // "") == "User" and ((.authorAssociation // "") | IN("OWNER", "MEMBER", "COLLABORATOR"))) end;
      ([.reviews.nodes[]? | select((.state == "CHANGES_REQUESTED" or .state == "COMMENTED") and rvwho)]
       | sort_by(.submittedAt // "") | last) as $n
    | (if $n == null then "-" else (($n.state | ascii_downcase) + "@" + ($n.submittedAt // "-")) end)
      + (if any(.latestOpinionatedReviews.nodes[]?; .state == "CHANGES_REQUESTED" and ((.commit.oid // $h) == $h) and rvwho) then "!" else "" end);' \
    "$WAKE_FLEET_LOGINS" "$WAKE_IGNORE" "${WAKE_HUMAN:-}" "${WAKE_PANEL:-}"
}

# wake_review_ctx ROWS NUM — what a sleeper's PR is judged by: its merge
# state, its CI gate grade and its review column. Only the gate's grade (the
# coarse check column moves on housekeeping), and green and pending are one:
# a rerun the floor started is no work for the builder.
wake_review_ctx() {
  awk -v n="$2" '$1 == "P" && $2 == n {
      g = $11; if (g == "green" || g == "pending") g = "ok"
      print ($7 == "" ? "-" : $7) "/" (g == "" ? "-" : g) "/" ($13 == "" ? "-" : $13); f = 1 }
    END { if (!f) print "-" }' <<<"$1"
}

# wake_review_issue LOGIN ROWS CLOSES REFS — the issue the member's PR is for:
# its claim on the board (an issue labelled LABEL_CLAIMED and assigned to it,
# as the builder's own claim reads it), the one the PR names when it holds
# several; with no claim on the board, the issue the body closes, then the one
# it `Refs`; `-` with none.
wake_review_issue() {
  local claimed n
  claimed="$(awk -v me="$1" -v l="${LABEL_CLAIMED:-claimed}" '
    $1 == "I" && index("," $4 ",", "," l ",") && index("," $5 ",", "," me ",") { print $2 }' <<<"$2")"
  for n in "$3" "$4"; do
    if [ -n "$claimed" ] && grep -qxF -- "$n" <<<"$claimed"; then echo "$n"; return 0; fi
  done
  if [ -n "$claimed" ] && [ "$(wc -l <<<"$claimed")" -eq 1 ]; then echo "$claimed"; return 0; fi
  for n in "$3" "$4"; do
    case "$n" in ''|-|*[!0-9]*) ;; *) echo "$n"; return 0 ;; esac
  done
  echo -
}

# wake_review_needs_human LOGIN REPO ISSUE — rc 0 when the member waits on a
# person instead (#898's record, LABEL_NEEDS_HUMAN): an issue assigned to it,
# or the PR's issue, carries the label.
wake_review_needs_human() {
  local repo
  for repo in "${!ROWS[@]}"; do
    awk -v me="$1" -v l="${LABEL_NEEDS_HUMAN:-state:needs-human}" -v r="$repo" -v cr="$2" -v c="$3" '
      $1 == "I" && index("," $4 ",", "," l ",") && (index("," $5 ",", "," me ",") || (r == cr && $2 == c)) { f = 1 }
      END { exit !f }' <<<"${ROWS[$repo]}" && return 0
  done
  return 1
}

# wake_review_pr BOX LOGIN — `<repo>#<pr> <issue|-> <ctx>` when the member
# may sleep awaiting review, nothing otherwise: exactly one open PR of its
# own on the boards read, not a draft, not conflicting, its review column read
# (not `?`) and no changes owed on its head (`!`), its CI gate green — or
# pending with a wait parked on that PR (park-until.sh's `.wait-*`) — and no
# item of its waiting on a person. The idle guards are the caller's.
wake_review_pr() {
  local box="$1" login="$2" repo hits="" line n=0 num draft merge closes gate rv refs issue
  [ -n "$login" ] || return 0
  for repo in "${!ROWS[@]}"; do
    while IFS= read -r line; do
      [ -n "$line" ] || continue
      hits="$repo $line"; n=$((n + 1))
    done < <(awk -v me="$login" '$1 == "P" && $4 == me' <<<"${ROWS[$repo]}")
  done
  [ "$n" -eq 1 ] || return 0
  read -r repo _ num _ _ draft _ merge _ _ closes gate _ rv refs _ <<<"$hits"
  { [ "$draft" = 0 ] && [ "$merge" != conflict ]; } || return 0
  case "${rv:-?}" in '?'|*'!') return 0 ;; esac
  case "${gate:-}" in
    green) ;;
    pending)
      wake_states "$box" .wait- 2>/dev/null | awk -F'\t' -v r="$repo" -v n="$num" '
        { split($2, w, " "); if (w[1] == r && w[2] == n) f = 1 } END { exit !f }' || return 0 ;;
    *) return 0 ;;
  esac
  issue="$(wake_review_issue "$login" "${ROWS[$repo]}" "${closes:--}" "${refs:--}")"
  ! wake_review_needs_human "$login" "$repo" "$issue" || return 0
  printf '%s#%s %s %s\n' "$repo" "$num" "$issue" "$(wake_review_ctx "${ROWS[$repo]}" "$num")"
}

# wake_review_stamp_ok VALUE — rc 0 when VALUE is a board read as the tick
# writes one (`YYYY-MM-DDTHH:MM:SSZ`) that is a real time and not in the
# future: a torn or garbled `in-review-seen` file, or a clock set back, is
# never a `since`.
wake_review_stamp_ok() {
  local at
  case "${1:-}" in [0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-6][0-9]Z) ;; *) return 1 ;; esac
  at="$(date -u -d "$1" +%s 2>/dev/null)" || return 1
  [ "$at" -le "$(date -u +%s)" ]
}

# wake_review_seen BOX STATE COUNT PROBE DRY ROLES — once a tick, after the
# box's idle count is read (cli/crew tick_run), a builder's `in-review-seen`
# (wake_review_seen_file): `since`, from which its next review sleep reads
# comments, and `quiet`, the last read that saw it not working. COUNT is the
# count as read (a running box's, from wake_review_idle_sh; a stopped box's,
# the store's), PROBE that read's `free` or `busy`. The invariant (#1061): a
# director's comment made after the box last read the thread is never lost,
# and one it read wakes it at most once more. The host sees work, not reads:
# a duty session — the plain `0` idle_ticks_account writes — is a read;
# nothing else is (a `0 operator` or `0 woken` is a 0 no duty session wrote).
#   stopped, asleep in review (its record) at a count N>0: since and quiet
#                  are this read (TICK_BOARD_AT): every comment after the
#                  record's own since wakes it, and its sessions start later.
#                  Called after wake_review_filter, so a record that tick
#                  dropped without a wake (needs-human) stamps nothing
#   running, a plain 0, free or busy: since is quiet. quiet was a read that
#                  saw no session at a count N>0, so this 0 was written by a
#                  session that began after it (the probe runs before the
#                  count is read). With no quiet, since is kept.
#   running, free, N>0: quiet is this read; since is kept
# Anything else writes nothing: a stopped box not asleep in review (the
# count it stopped with may be a stale 0, from before the stop), a busy read
# of N>0 (the run holding the lock has not counted: moving quiet into it
# would put a reply made during it before since), a tagged 0, a count or
# probe not read, `?`, frozen, a dry run, another role. A since never
# stamped (hire, this upgrade, a garbled file: wake_review_stamp_ok) is
# WAKE_REVIEW_EVER, never a read's own time. Accepted limits, each a wake
# too many and never a comment lost: the comment that woke it, made within
# WAKE_REVIEW_SLACK_S of the waking read, wakes it once more; a session's 0
# that no read saw (a no-op tick counted first) keeps since earlier; a box
# never stamped wakes once for any director's comment on its PR or issue.
# Two named exceptions can lose a comment (#1063, P1 and P2; superseded by
# bus messaging, #987): a duty session that did not read this PR's threads,
# and a comment wake whose session never runs.
WAKE_REVIEW_EVER=2008-01-01T00:00:00Z
wake_review_seen() {
  local sf since="" quiet=""
  [ "${5:-0}" != 1 ] && [ -n "${TICK_BOARD_AT:-}" ] || return 0
  case " $6 " in *" builder "*) ;; *) return 0 ;; esac
  case "$3" in ''|*[!0-9]*) return 0 ;; esac
  [ "${#3}" -le 9 ] || return 0
  sf="$(wake_review_seen_file "$1")"
  { { read -r since; read -r quiet; } <"$sf"; } 2>/dev/null || :
  wake_review_stamp_ok "$since" || since=""
  wake_review_stamp_ok "$quiet" || quiet=""
  case "$2:$4:$((10#$3))" in
    stopped:*:0) return 0 ;;
    stopped:*) [ -f "$(wake_review_file "$1")" ] || return 0
      since="$TICK_BOARD_AT"; quiet="$TICK_BOARD_AT" ;;
    running:free:0|running:busy:0) since="${quiet:-${since:-$WAKE_REVIEW_EVER}}" ;;
    running:free:*) quiet="$TICK_BOARD_AT"; since="${since:-$WAKE_REVIEW_EVER}" ;;
    *) return 0 ;;
  esac
  { mkdir -p "${sf%/*}" && printf '%s\n%s\n' "$since" "$quiet" >"$sf"; } 2>/dev/null || :
}

# wake_review_idle_sh — the shell a running box answers its idle count with,
# once a tick (cli/crew tick_run): `<count>\n<free|busy>`, in one printf, so
# a cut answer has no state line and is read as unread. Busy is an operator's
# session from the floor (wake_operator_probe_sh, as drain_probe reads it) or
# a run holding the duty's lock. Both are probed BEFORE the count is read: a
# session that ends between the probe and the read began after the probe, so
# a free read's count never predates a session that was running. A box
# without flock runs no duty at all (tick.sh), and reads free.
wake_review_idle_sh() {
  # shellcheck disable=SC2016  # expanded in the box, not here
  printf '%s' 's=free; if ( '"$(wake_operator_probe_sh)"'; exit 1 ) >/dev/null 2>&1; then s=busy; fi; [ "$s" = busy ] || ! command -v flock >/dev/null 2>&1 || flock -n ~/duty/.duty.lock true 2>/dev/null || s=busy; i="$(head -n1 ~/duty/.idle-ticks 2>/dev/null)"; printf "%s\n%s\n" "$i" "$s"'
}

# wake_review_note BOX LOGIN ROLES — at the idle stop: the record written when
# a builder's PR qualifies (wake_review_pr), removed otherwise. Its `since` is
# when the box last worked (wake_review_seen: the last read that saw it not
# working before its last session acted, or the read that saw it asleep in
# review before it woke), not the stop: nothing answers a comment on a ready
# PR while the box idles awake — only the resume session a `comment#` buys
# does — so a comment made since then (a reply in the dwell to the answer
# that wake gave) wakes it again, and one the build's sessions read does not.
# A box with no stamp reads every comment (WAKE_REVIEW_EVER): a wake too
# many, never one lost. A comment it slept through in a plain sleep, before
# it woke, is not read (#1061, an accepted limit: no lane answered it before
# either).
wake_review_note() {
  local f pr="" ref issue ctx since=""
  f="$(wake_review_file "$1")"
  case " $3 " in *" builder "*) pr="$(wake_review_pr "$1" "$2")" ;; esac
  if [ -z "$pr" ]; then rm -f "$f"; return 0; fi
  read -r ref issue ctx <<<"$pr"
  { read -r since <"$(wake_review_seen_file "$1")"; } 2>/dev/null || :
  wake_review_stamp_ok "$since" || since="$WAKE_REVIEW_EVER"
  mkdir -p "${f%/*}" && printf '%s %s %s %s\n' "$ref" "$since" "$issue" "$ctx" >"$f"
}

# wake_review_commented REPO PR ISSUE SINCE — rc 0 when someone who may
# direct the work commented on the PR or on its issue after SINCE (less
# WAKE_REVIEW_SLACK_S), or edited a comment since. Each thread is one
# paginated REST read of the comments updated since then (GitHub filters; none
# hides behind older ones). A thread that cannot be read (an issue deleted or
# moved) never mutes the other, and what a read that failed half-way did
# return still counts; each failure is left in WAKE_REVIEW_READ_FAILED
# (`#<n>: <gh's last word>`) for the caller to say. Who counts: FLEET_HUMAN
# always; otherwise the repository's owner, a member of the organization that
# owns it or an invited collaborator — GitHub's author_association OWNER,
# MEMBER or COLLABORATOR, which is not write access (a member may hold none
# on the repository, a collaborator only read) — that is a `User` (an author of unknown type
# is judged by name: a `bot` word is a bot), not one of the fleet's own logins
# (the member's among them) and not an ignored machine account
# (wake_fleet_logins_load). Anyone else's comment (CONTRIBUTOR,
# FIRST_TIME_CONTRIBUTOR, NONE…) wakes nothing and buys no session: the
# builder sees it on its next ordinary run.
WAKE_REVIEW_READ_FAILED=""
wake_review_commented() {
  local repo="$1" pr="$2" issue="$3" since="$4" n out threads err why
  wake_fleet_logins
  WAKE_REVIEW_READ_FAILED=""
  # Decision-path fallback: an unparseable `since` is read as it stands.
  since="$(date -u -d "$since - ${WAKE_REVIEW_SLACK_S:-120} sec" +%Y-%m-%dT%H:%M:%SZ 2>/dev/null)" || since="$4"
  threads="$pr"; [ "$issue" = "$pr" ] || threads="$pr $issue"
  err="$(mktemp)"
  for n in $threads; do
    case "$n" in ''|-|*[!0-9]*) continue ;; esac
    if ! out="$(wake_gh api --paginate "repos/$repo/issues/$n/comments?since=$since&per_page=100" \
        --jq '.[] | "\(.user.login // "-") \(.user.type // "-") \(.updated_at // .created_at // "-") \(.author_association // "-")"' 2>"$err")"; then
      why="$(sed '/^[[:space:]]*$/d' "$err" 2>/dev/null | tail -n1 | cut -c1-200)"
      WAKE_REVIEW_READ_FAILED="${WAKE_REVIEW_READ_FAILED:+$WAKE_REVIEW_READ_FAILED; }#$n: ${why:-gh gave no reason}"
    fi
    awk -v since="$since" -v human="${WAKE_HUMAN:-}" -v fleet="$WAKE_FLEET_LOGINS" -v ignore="$WAKE_IGNORE" '
      { l = tolower($1); t = $2; at = $3; a = $4
        if (!(at > since) || l == "" || l == "-") next
        if (human != "" && l == human) { f = 1; exit }
        if (index(fleet, " " l " ") || index(ignore, " " l " ")) next
        if (a != "OWNER" && a != "MEMBER" && a != "COLLABORATOR") next
        if (t == "User") { f = 1; exit }
        if ((t == "" || t == "-") && l !~ /\[bot\]$|(^|[-_])bot([-_]|$)/) { f = 1; exit } }
      END { exit !f }' <<<"$out" && { rm -f -- "$err"; return 0; }
  done
  rm -f -- "$err"
  return 1
}

# wake_review_direct REPO PR — a sleeper's own PR, read directly when the
# board's capped read left it out: `<state>\t<P row>\t<review column>`, the
# row graded as the board grades one (wake_pr_row_jq, from the same fields
# gh's listing flattens), the column judged on the PR as GitHub gave it (its
# review requests open, so a partial round holds there too), or nothing and
# rc 1 when unreadable.
wake_review_direct() {
  local out
  out="$(wake_gh api graphql -f owner="${1%%/*}" -f name="${1#*/}" -F pr="$2" -f query='
    query($owner:String!,$name:String!,$pr:Int!){ repository(owner:$owner,name:$name){ '"$(wake_review_conf_field)"' pullRequest(number:$pr){
      number state updatedAt isDraft mergeable '"$(wake_review_fields)"'
      commits(last:1){ nodes{ commit{ statusCheckRollup{ contexts(first:100){ nodes{ __typename
        ... on CheckRun{ name status conclusion startedAt checkSuite{ workflowRun{ workflow{ name } } } }
        ... on StatusContext{ context state } } } } } } } } } }' 2>/dev/null)" || return 1
  jq -r "$(wake_review_token_def)"' (.data.repository.object.text // "") as $conf | .data.repository.pullRequest | select(. != null) | . as $o
    | (. + {reviewRequests: [], labels: [], body: "",
            statusCheckRollup: [(.commits.nodes[0].commit.statusCheckRollup.contexts.nodes // [])[]
              | if .__typename == "CheckRun" then . + {workflowName: (.checkSuite.workflowRun.workflow.name // "")} else . end]}) as $p
    | ([$p] | '"$(wake_pr_row_jq)"') as $row
    | "\($p.state)\t\($row)\t\($o | rvtok($conf))"' <<<"$out" 2>/dev/null
}

# wake_review_reasons BOX STATE LOGIN DRY — the reasons a member asleep
# awaiting review has beside its board's: `closed#<repo>#<pr>` once the PR is
# off the open list (merged or closed: it cleans up and takes the next issue,
# ready or not), and `comment#<repo>#<pr>` for a comment since it last worked
# (wake_review_commented) or a whole round's findings. A PR a capped read left
# out is read directly: closed, or its context moved (`pr#<repo>#<pr> -`).
# None carries a timestamp, so no ledger and no set-aside answers them. A
# sleeper whose item now waits on a person reads none of them (its record
# goes in wake_review_filter). A merge or close seen is kept in the record
# (ctx `closed`): `closed#` goes on until the box runs, and the floor drops
# IN REVIEW at once, though admission holds the start. A RUNNING member's
# record goes once its idle count is reset under the duty's lock (kept, and
# the reset tried again, while the box does not answer or the lock stays
# held): a woken sleeper earns a full dwell before it sleeps again
# (wake_review_seen stamps when it last worked). A board not read this tick
# says nothing; a repository the fleet no longer has takes the record with it.
wake_review_reasons() {
  local f ref since issue ctx repo num rows d st row tok now then_rv
  f="$(wake_review_file "$1")"
  [ -f "$f" ] || return 0
  if [ "$2" = running ]; then
    [ "${4:-0}" = 1 ] || { bxn "$1" "$(wake_review_reset_sh)" >/dev/null 2>&1 && rm -f "$f"; } || true
    return 0
  fi
  read -r ref since issue ctx <"$f" || return 0
  repo="${ref%#*}"; num="${ref##*#}"
  if declare -F tick_registry >/dev/null && ! grep -qxF -- "$repo" <<<"$(tick_registry 2>/dev/null)"; then
    [ "${4:-0}" = 1 ] || rm -f "$f"
    return 0
  fi
  if [ "$ctx" = closed ]; then echo "closed#$ref -"; return 0; fi
  [ -n "${ROWS[$repo]+x}" ] || return 0
  rows="${ROWS[$repo]}"
  if ! awk -v n="$num" '$1 == "P" && $2 == n { f = 1 } END { exit !f }' <<<"$rows"; then
    if [ "$(grep -c '^P ' <<<"$rows")" -lt "${WAKE_PR_LIMIT:-100}" ]; then wake_review_closed "$f" "$ref" "$since" "$issue" "${4:-0}"; return 0; fi
    # The read hit WAKE_PR_LIMIT and may have left it out: read it.
    d="$(wake_review_direct "$repo" "$num")" || return 0
    [ -n "$d" ] || return 0
    IFS=$'\t' read -r st row tok <<<"$d"
    if [ "$st" != OPEN ]; then wake_review_closed "$f" "$ref" "$since" "$issue" "${4:-0}"; return 0; fi
    row="$(awk -v t="${tok:-?}" '{ $13 = t; print }' <<<"$row")"
    [ "$(wake_review_ctx "$row" "$num")" = "$ctx" ] || echo "pr#$ref -"
    rows="$row"
  fi
  wake_review_needs_human "$3" "$repo" "$issue" && return 0
  # A review with findings (COMMENTED) is a comment too: the resume session
  # that answers a comment answers it (the review alone, a `pr#`, buys the
  # builder no session on a ready PR). The column holds a panel's review only
  # once its round is whole (wake_review_token_def).
  now="$(awk -v n="$num" '$1 == "P" && $2 == n { print $13 }' <<<"$rows")"
  then_rv="${ctx#*/}"; then_rv="${then_rv#*/}"
  case "$now" in
    commented@*) [ "${now%!}" = "${then_rv%!}" ] || { echo "comment#$ref -"; return 0; } ;;
  esac
  if wake_review_commented "$repo" "$num" "$issue" "$since"; then echo "comment#$ref -"; fi
  # A read that failed is said once a tick (the board's are, #876): else a
  # lasting failure would mean no comment ever wakes it, and nothing said.
  [ -z "$WAKE_REVIEW_READ_FAILED" ] || echo "  $1: the comment read of $repo failed (${WAKE_REVIEW_READ_FAILED}) — a comment there wakes it once a read succeeds" >&2
  return 0
}

# wake_review_closed FILE REF SINCE ISSUE DRY — `closed#REF`, the PR off the
# open list, and the record kept with ctx `closed` (wake_review_reasons).
wake_review_closed() {
  echo "closed#$2 -"
  [ "$5" = 1 ] || printf '%s %s %s closed\n' "$2" "$3" "$4" >"$1"
}

# wake_review_reset_sh — the shell a woken sleeper's box runs to restart its
# dwell: its idle count to 0 under the duty's lock (a duty tick between its
# read and write of the count would put N+1 back over it), waiting a little;
# a lock still held fails it, and the host tries again next tick. A box
# without flock writes it as it can. The 0 is tagged `0 woken`: no duty
# session wrote it, so it moves no review-sleep stamp (wake_review_seen),
# and the box's next tick counts on from it (idle_ticks_account: 1).
wake_review_reset_sh() {
  # shellcheck disable=SC2016  # expanded in the box, not here
  printf '%s' 'cd ~/duty || exit 1; if command -v flock >/dev/null 2>&1; then exec 9>>.duty.lock && flock -w 10 9 || exit 1; fi; printf "0 woken\n" >.idle-ticks'
}

# wake_review_filter BOX STATE LOGIN DRY — stdin's surviving reasons, with the
# sleeper's own `pr#` turned into `veto:pr#…:in-review` while the PR's merge
# state, gate grade and review column (wake_review_ctx) are the ones it slept
# on: a label, a bot's comment, an approval, a red check outside the gate or
# any other bare `updatedAt` move costs no boot. A review, the gate going red,
# a conflict wake it. A sleeper whose item now waits on a person sleeps on,
# plainly: the record goes once this tick's reasons are read.
wake_review_filter() {
  local f ref issue ctx line
  f="$(wake_review_file "$1")"
  if [ "$2" = running ] || [ ! -f "$f" ]; then cat; return 0; fi
  read -r ref _ issue ctx <"$f"
  while IFS= read -r line; do
    if [ "${line%% *}" = "pr#$ref" ] && [ "$(wake_review_ctx "${ROWS[${ref%#*}]:-}" "${ref##*#}")" = "$ctx" ]; then
      echo "veto:pr#$ref:in-review"; continue
    fi
    printf '%s\n' "$line"
  done
  [ "${4:-0}" = 1 ] || [ -z "${ROWS[${ref%#*}]+x}" ] || ! wake_review_needs_human "$3" "${ref%#*}" "$issue" || rm -f "$f"
}

# wake_operator_probe_sh — the shell drain_probe and wake_review_idle_sh run
# first in the box: an operator's session from the floor (floor/actions.py
# MESSAGE_SH) runs outside the duty's lock and holds
# `~/duty/.operator-session.<tok>` while it runs:
# `<pid> <boot id> <pid's start time> <started, epoch s> <deadline, epoch s>`.
# It reads busy, aged from its start (so --force-after applies), only while
# that very process lives — the same boot, the pid's own start time (field 22
# of /proc/<pid>/stat), never a reused pid — and its deadline (the session's
# timeout and a margin) has not passed. Any other marker is stale: removed.
wake_operator_probe_sh() {
  # shellcheck disable=SC2016  # expanded in the box, not here
  printf '%s' 'boot="$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)"; now="$(date +%s)"; for m in "$HOME"/duty/.operator-session.*; do [ -f "$m" ] || continue; op=""; ob=""; os=""; ot=""; od=""; read -r op ob os ot od _ <"$m" 2>/dev/null || true; st=""; case "$op" in ""|*[!0-9]*) ;; *) [ ! -r "/proc/$op/stat" ] || st="$(sed "s/.*) //" "/proc/$op/stat" 2>/dev/null | cut -d" " -f20)" ;; esac; case "$ot:$od:$now" in *[!0-9:]*|:*|*::*|*:) st="" ;; esac; if [ -n "$st" ] && [ "$st" = "$os" ] && [ -n "$boot" ] && [ "$ob" = "$boot" ] && [ "$now" -le "$od" ]; then a=$((now - ot)); [ "$a" -ge 0 ] || a=0; printf "busy %s\n" "$a"; exit 0; fi; rm -f "$m"; done'
}
