#!/usr/bin/env bash
# shared/test/host-tick.sh — the host's wake decision (#759), offline: the
# board and the store are fixtures behind wake_gh and wake_store, so every
# rule — reasons by role, the three vetoes, the why token, the digest — is
# driven with no network, no box and no host.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=shared/test/lib.sh
source "$HERE/lib.sh"
unset CREW_CONFIG_DIR CREW_EXPECT_OPERATOR_CONFIG
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# shellcheck source=shared/lib/host/wake.sh
source "$ROOT/shared/lib/host/wake.sh"

# --- the board as rows, through a gh that answers fixtures -----------------
HT_GH_LOG="$TMP/gh.log"
wake_gh() {
  printf '%s\n' "$*" | tr '\n' ' ' >>"$HT_GH_LOG"; echo >>"$HT_GH_LOG"
  [ "${HT_GH_FAIL:-}" != "$1" ] || return 1
  case "$1" in
    issue) printf 'I 12 2026-10-23T10:00:00Z ready -\nI 13 2026-10-23T09:00:00Z attention,ready dan-claude-bot\nI 14 2026-10-23T08:00:00Z needs-triage -\n' ;;
    pr)    printf 'P 20 2026-10-23T11:00:00Z dan-claude-bot 0 codex-bot\nP 21 2026-10-23T07:00:00Z someone 1 dan-claude-bot\n' ;;
    api)   printf 'D 5 2026-10-23T06:00:00Z\n' ;;
  esac
}
rows="$(wake_board_rows o/r)"; rows_rc=$?
t board-rows-join-the-three-reads 6 "$(printf '%s\n' "$rows" | grep -c .)"
t board-rows-read-rc 0 "$rows_rc"
t board-reads-issues-prs-and-discussions-once-each "1 1 1" \
  "$(printf '%s %s %s' "$(grep -c '^issue list' "$HT_GH_LOG")" "$(grep -c '^pr list' "$HT_GH_LOG")" "$(grep -c '^api graphql' "$HT_GH_LOG")")"
HT_GH_FAIL='pr'; failed_rows="$(wake_board_rows o/r 2>"$TMP/read.err")"; failed_rc=$?; unset HT_GH_FAIL
t board-an-unreadable-read-names-which 1 "$(grep -c '^the pull requests read failed: gh gave no reason$' "$TMP/read.err")"
t board-an-unreadable-read-yields-nothing "" "$failed_rows"
t board-an-unreadable-read-is-1 1 "$failed_rc"
d1="$(printf '%s\n' "$rows" | wake_digest)"; d2="$(printf '%s\n' "$rows" | wake_digest)"
d3="$(printf '%s\nI 99 2026-10-23T12:00:00Z ready -\n' "$rows" | wake_digest)"
t digest-is-stable "$d1" "$d2"
t digest-moves-with-the-board 0 "$([ "$d1" = "$d3" ] && echo 1 || echo 0)"

# --- reasons by role --------------------------------------------------------
reasons_of() { wake_reasons "$1" "$2" o/r "$rows" | sort | paste -sd'|' -; }
t reasons-builder-sees-the-unassigned-ready-issue-and-its-own-pr \
  "attention#o/r#13 2026-10-23T09:00:00Z|pr#o/r#20 2026-10-23T11:00:00Z|ready#o/r#12 2026-10-23T10:00:00Z" \
  "$(reasons_of builder dan-claude-bot)"
# PR 21 requests dan-claude-bot but is a DRAFT: no review is owed on a draft
# (#981), so the reviewer wakes for the attention item alone.
t reasons-reviewer-sees-the-attention-not-the-draft-request "attention#o/r#13 2026-10-23T09:00:00Z" \
  "$(reasons_of reviewer dan-claude-bot)"
# #981: a draft is never reviewed, so it wakes no reviewer. The coarse check
# column is left to the box's pickup gate: a superseded cancelled run reads
# `red` here while the head is green.
t reasons-981-ready-request-wakes-the-reviewer "review#o/r#40 2026-10-23T07:00:00Z" \
  "$(wake_reasons reviewer rv o/r 'P 40 2026-10-23T07:00:00Z au 0 rv ok ok - -')"
t reasons-981-draft-request-wakes-no-reviewer "" \
  "$(wake_reasons reviewer rv o/r 'P 41 2026-10-23T07:00:00Z au 1 rv ok ok - -')"
t reasons-981-coarse-red-is-the-boxs-call "review#o/r#42 2026-10-23T07:00:00Z" \
  "$(wake_reasons reviewer rv o/r 'P 42 2026-10-23T07:00:00Z au 0 rv ok red - -')"
t reasons-981-the-author-still-wakes-on-a-red-draft "pr#o/r#43 2026-10-23T07:00:00Z" \
  "$(wake_reasons builder au o/r 'P 43 2026-10-23T07:00:00Z au 1 rv ok red - -')"
t reasons-triage-sees-the-whole-board-and-the-untriaged-issue "board#o/r -|triage#o/r#14 2026-10-23T08:00:00Z" "$(reasons_of triage nobody)"
# The precise reason (#763 round 3): an untriaged issue — needs-triage, or a
# stray with no queue label that is not an epic — is triage's own item, read
# by the ledger veto and the idle set-aside as one; a labelled issue is not.
t reasons-a-stray-with-no-queue-label-is-triage-work 1 "$(wake_reasons triage nobody o/r 'I 30 2026-10-23T08:00:00Z - -' | grep -c '^triage#o/r#30 2026-10-23T08:00:00Z$')"
t reasons-a-stray-with-only-a-flag-is-triage-work 1 "$(wake_reasons triage nobody o/r 'I 31 2026-10-23T08:00:00Z attention,operator -' | grep -c '^triage#o/r#31 ')"
t reasons-a-queue-labelled-issue-is-not-triage-work 0 "$(wake_reasons triage nobody o/r $'I 32 2026-10-23T08:00:00Z claimed -\nI 33 2026-10-23T08:00:00Z blocked,operator -' | grep -c '^triage#')"
t reasons-an-epic-is-not-triage-work 0 "$(wake_reasons triage nobody o/r 'I 34 2026-10-23T08:00:00Z epic -' | grep -c '^triage#')"
t reasons-the-label-names-are-the-confs "triage#o/r#35 2026-10-23T08:00:00Z" "$(LABEL_NEEDS_TRIAGE=por-clasificar LABEL_READY=lista wake_reasons triage nobody o/r $'I 35 2026-10-23T08:00:00Z por-clasificar -\nI 36 2026-10-23T08:00:00Z lista -' | grep '^triage#' | paste -sd'|' -)"
t reasons-an-assigned-ready-issue-is-not-ready-work 0 "$(reasons_of builder other | grep -c 'ready#o/r#13')"
t reasons-no-login-no-personal-work "ready#o/r#12 2026-10-23T10:00:00Z" "$(reasons_of builder "")"
t reasons-a-draft-of-someone-else-is-nobodys-review 0 "$(reasons_of reviewer codex-bot | grep -c 'review#o/r#21')"
t reasons-a-review-request-on-an-open-pr-counts 1 "$(reasons_of reviewer codex-bot | grep -c 'review#o/r#20')"
t reasons-an-empty-board-wakes-nobody "" "$(wake_reasons 'triage builder' dan-claude-bot o/r "")"

# --- the vetoes, from a store that answers fixtures --------------------------
HT_LEDGER=""; HT_BREAKER=""; HT_COUNT=0
wake_store() {
  case "$1" in
    ledger) [ -n "$HT_LEDGER" ] && printf '%s\n' "$HT_LEDGER" ;;
    state) case "$*" in *".session-terminal.$HT_BREAKER"*) [ -n "$HT_BREAKER" ] && printf '3\ttripped\t9\tno\t0\t0\n' ;; *) return 1 ;; esac ;;
    sessions-count) printf '%s\n' "$HT_COUNT" ;;
  esac
}
R="$(wake_reasons builder dan-claude-bot o/r "$rows")"
t veto-nothing-vetoes-a-fresh-board 0 "$(wake_veto alpha "$R" | grep -c '^veto:')"
HT_LEDGER=$'o/r#12 2026-10-23T10:00:00Z\no/r#20 2026-10-23T10:00:00Z'
t veto-a-seen-item-at-its-timestamp-is-dropped 1 "$(wake_veto alpha "$R" | grep -c '^veto:ready#o/r#12:seen$')"
t veto-an-item-seen-before-it-moved-still-wakes 0 "$(wake_veto alpha "$R" | grep -c '^veto:pr#o/r#20:')"
HT_LEDGER=""
HT_BREAKER=build
t veto-a-tripped-lane-drops-its-reasons "veto:pr#o/r#20:breaker-build|veto:ready#o/r#12:breaker-build" \
  "$(wake_veto alpha "$R" | grep '^veto:' | sort | paste -sd'|' -)"
t veto-a-tripped-lane-leaves-the-others 1 "$(wake_veto alpha "$R" | grep -c '^attention#o/r#13 ')"
HT_BREAKER=""
# shellcheck disable=SC2034  # read through ${!var} by wake_budget_exhausted
export BUDGET_SESSIONS_BUILD=12 BUDGET_WINDOW=86400; HT_COUNT=12
t veto-an-exhausted-budget-drops-the-lane 2 "$(wake_veto alpha "$R" | grep -c ':budget-build$')"
HT_COUNT=11
t veto-a-budget-with-room-wakes 0 "$(wake_veto alpha "$R" | grep -c ':budget-')"
export BUDGET_SESSIONS_BUILD=0; HT_COUNT=999
t veto-no-ceiling-no-veto 0 "$(wake_veto alpha "$R" | grep -c ':budget-')"
# A due wait is answered by the RESUME session, so the resume lane's spent
# budget vetoes it — otherwise a refused resume woke the box every tick.
export BUDGET_SESSIONS_RESUME=1; HT_COUNT=1
t veto-a-due-wait-is-vetoed-by-the-resume-lanes-budget 'veto:wait#o/r#5:budget-resume' "$(wake_veto alpha 'wait#o/r#5 -')"
# A person's comment on a PR asleep in review (#1061) buys a RESUME session
# (the one that answers it): that lane's budget vetoes it. A merge or close
# wakes the builder to take its next issue: the build lane's.
t veto-a-comment-wake-is-vetoed-by-the-resume-lanes-budget 'veto:comment#o/r#61:budget-resume' "$(wake_veto alpha 'comment#o/r#61 -')"
export BUDGET_SESSIONS_BUILD=1
t veto-a-closed-wake-is-vetoed-by-the-build-lanes-budget 'veto:closed#o/r#61:budget-build' "$(wake_veto alpha 'closed#o/r#61 -')"
unset BUDGET_SESSIONS_BUILD BUDGET_SESSIONS_RESUME BUDGET_WINDOW HT_COUNT
t veto-triage-board-reason-is-never-ledger-vetoed 1 "$(HT_LEDGER='o/r#12 2099-01-01T00:00:00Z' wake_veto alpha "board#o/r -" | grep -c '^board#o/r -$')"
# ...while the precise triage item is: the box's `.seen-triage-board` ledger
# names the issue at its updatedAt once a session has looked at it.
t veto-a-triage-item-the-ledger-holds-is-dropped 'veto:triage#o/r#14:seen' "$(HT_LEDGER='o/r#14 2026-10-23T08:00:00Z' wake_veto gamma 'triage#o/r#14 2026-10-23T08:00:00Z')"
t veto-a-triage-item-that-moved-since-still-wakes 'triage#o/r#14 2026-10-23T09:00:00Z' "$(HT_LEDGER='o/r#14 2026-10-23T08:00:00Z' wake_veto gamma 'triage#o/r#14 2026-10-23T09:00:00Z')"

# --- the why token -----------------------------------------------------------
t why-joins-the-surviving-reasons "attention#o/r#13,pr#o/r#20,ready#o/r#12" "$(wake_why "$(wake_veto alpha "$R" | sort)")"
HT_BREAKER=build
t why-drops-the-vetoed-ones "attention#o/r#13" "$(wake_why "$(wake_veto alpha "$R")")"
HT_BREAKER=""
t why-is-empty-when-nothing-survives "" "$(wake_why "veto:ready#o/r#12:seen")"

# ── #760 — a parked wait wakes the member when its checks conclude ─────────
HT_STATES=""; HT_PENDING=0; HT_HEAD=h1
wake_store() {
  case "$1" in
    states) [ -n "$HT_STATES" ] && printf '%s\n' "$HT_STATES" ;;
    *) return 1 ;;
  esac
}
wake_gh() { printf '{"headRefOid":"%s","statusCheckRollup":[%s]}\n' "$HT_HEAD" "$([ "$HT_PENDING" -gt 0 ] && printf '{"status":"IN_PROGRESS","conclusion":null}')"; }
t wait-no-parks-no-reasons "" "$(wake_wait_reasons alpha)"
HT_STATES=$'.wait-o_r-7\to/r 7 h1 2026-10-23T10:00:00Z'
HT_PENDING=1
t wait-a-pending-park-is-not-a-reason "" "$(wake_wait_reasons alpha)"
HT_PENDING=0
t wait-a-concluded-park-is-a-reason "wait#o/r#7 -" "$(wake_wait_reasons alpha)"
HT_PENDING=1; HT_HEAD=h2
t wait-a-moved-head-is-a-reason "wait#o/r#7 -" "$(wake_wait_reasons alpha)"
HT_STATES=$'.seen-build\to/r#1 2026-10-23T00:00:00Z'
t wait-other-state-files-are-not-parks "" "$(wake_wait_reasons alpha)"

# ── #762 — a deferred cut wakes the member when main's quiet window is due ──
t release-no-deferral-no-reasons "" "$(wake_release_reasons alpha)"
HT_STATES=".release-due-o_r	o/r $(( $(date +%s) + 600 ))"
t release-a-cut-not-yet-due-is-not-a-reason "" "$(wake_release_reasons alpha)"
HT_STATES=".release-due-o_r	o/r $(( $(date +%s) - 1 ))"
t release-a-due-cut-is-a-reason "release#o/r -" "$(wake_release_reasons alpha)"
HT_STATES=$'.release-due-o_r\to/r soon'
t release-an-unreadable-due-time-is-not-a-reason "" "$(wake_release_reasons alpha)"
HT_STATES=$'.release-cut-o_r\t91 release/x 0123abc'
t release-the-cut-record-is-not-a-deferral "" "$(wake_release_reasons alpha)"
# A RUNNING box's waits and due cuts are its own files, read live (#763
# round 5): the store's past-due copy of a cut the box already made, or a wait
# it already resumed, woke it every tick and never let it idle-stop.
HT_STATES=".release-due-o_r	o/r $(( $(date +%s) - 1 ))"$'\n.wait-o_r-7\to/r 7 h1 2026-10-23T10:00:00Z'
HT_PENDING=0; HT_HEAD=h1
t live-an-empty-live-read-is-no-due-cut "" "$(WAKE_STATES_LIVE_READ=1 WAKE_STATES_LIVE="" wake_release_reasons alpha)"
t live-an-empty-live-read-is-no-wait "" "$(WAKE_STATES_LIVE_READ=1 WAKE_STATES_LIVE="" wake_wait_reasons alpha)"
t live-the-boxs-own-due-cut-is-a-reason "release#o/r -" "$(WAKE_STATES_LIVE_READ=1 WAKE_STATES_LIVE=".release-due-o_r	o/r 1" wake_release_reasons alpha)"
t live-the-prefix-picks-only-its-files "" "$(WAKE_STATES_LIVE_READ=1 WAKE_STATES_LIVE=".release-due-o_r	o/r 1" wake_wait_reasons alpha)"
t live-no-live-read-falls-back-to-the-store "release#o/r -" "$(WAKE_STATES_LIVE="" wake_release_reasons alpha)"
# What a passed reason rests on (#763 round 6).
HT_CTX_ROWS=$'I 5 2026-10-23T10:00:00Z ready -\nP 7 2026-10-23T10:00:00Z me 0 - conflict red\nP 8 2026-10-23T10:00:00Z me 0 -\nP 9 2026-10-23T10:00:00Z other 0 - ok green'
t ctx-a-pr-rests-on-its-merge-state-and-checks "conflict/red" "$(wake_reason_ctx me "$HT_CTX_ROWS" 'pr#o/r#7')"
t ctx-a-short-row-reads-as-unknown "-/-" "$(wake_reason_ctx me "$HT_CTX_ROWS" 'pr#o/r#8')"
t ctx-a-ready-issue-rests-on-the-members-own-prs "7,8" "$(wake_reason_ctx me "$HT_CTX_ROWS" 'ready#o/r#5')"
t ctx-no-pr-of-mine-is-nothing "-" "$(wake_reason_ctx nobody "$HT_CTX_ROWS" 'ready#o/r#5')"
# #981: a review# rests on the reviewer's own grade, the last column — not
# the coarse check column, which counts housekeeping's cancelled runs.
HT_CTX_RV=$'P 10 2026-10-23T10:00:00Z me 0 rv ok red - - pending\nP 11 2026-10-23T10:00:00Z me 0 rv ok ok'
t ctx-981-a-review-rests-on-the-reviewers-grade "pending" "$(wake_reason_ctx rv "$HT_CTX_RV" 'review#o/r#10')"
t ctx-981-a-short-row-review-rests-on-nothing "-" "$(wake_reason_ctx rv "$HT_CTX_RV" 'review#o/r#11')"
# A pr# rests on the gate's grade too: the builder's gate holds the panel
# request on it, so a stopped builder is woken when CI settles.
t ctx-981-a-pr-rests-on-the-gates-grade-too "ok/red/pending" "$(wake_reason_ctx me "$HT_CTX_RV" 'pr#o/r#10')"
t ctx-981-a-pr-with-no-grade-is-as-before "ok/ok" "$(wake_reason_ctx me "$HT_CTX_RV" 'pr#o/r#11')"
t ctx-other-reasons-rest-on-nothing "-" "$(wake_reason_ctx me "$HT_CTX_ROWS" 'attention#o/r#5')"
# The board read carries both, from gh's own fields.
# #981: the reviewer's column, through wake_board_rows' own --jq program:
# graded only on a ready PR waiting on a review request.
# shellcheck disable=SC2317  # the stub is reached only through the library
ht981_col() { # column pr-json -> that column of its row
  ( HT981_PR="$2"
    wake_gh() { local a prev="" q=""; for a in "$@"; do [ "$prev" = --jq ] && q="$a"; prev="$a"; done
      [ "$1" != pr ] || jq -r "$q" <<<"[$HT981_PR]"; }
    wake_board_rows o/r | awk -v c="$1" '$1 == "P" { print $c }' )
}
ht981_pr() { # draft requests-json rollup-json [updatedAt]
  jq -cn --argjson d "$1" --argjson q "$2" --argjson r "$3" --arg u "${4:-T}" '{number:40,updatedAt:$u,author:{login:"au"},isDraft:$d,
    reviewRequests:$q,mergeable:"MERGEABLE",statusCheckRollup:$r,labels:[],body:""}'
}
ht981_run() { # workflow name status conclusion [startedAt]
  jq -cn --arg w "$1" --arg n "$2" --arg s "$3" --arg c "$4" --arg t "${5:-}" \
    '{__typename:"CheckRun",workflowName:$w,name:$n,status:$s,conclusion:(if $c == "" then null else $c end),startedAt:(if $t == "" then null else $t end)}'
}
HT981_Q='[{"login":"rv"}]'
HT981_SKIP="$(ht981_run ci ci-shell COMPLETED SKIPPED 2026-12-01T09:00:00Z)"
HT981_GUARD="$(ht981_run checks guards COMPLETED SUCCESS 2026-12-01T09:00:00Z)"
HT981_QUEUED="$(ht981_run ci ci-shell QUEUED '')"
HT981_PASS="$(ht981_run ci ci-shell COMPLETED SUCCESS 2026-12-01T10:00:00Z)"
HT981_FAIL="$(ht981_run ci ci-shell COMPLETED FAILURE 2026-12-01T10:00:00Z)"
HT981_HKX="$(ht981_run housekeeping labels COMPLETED CANCELLED 2026-12-01T10:00:00Z)"
HT981_HKRUN="$(ht981_run housekeeping labels IN_PROGRESS '' 2026-12-01T10:00:00Z)"
ht981_rv() { ht981_col 11 "$(ht981_pr "${2:-false}" "${3:-$HT981_Q}" "$1")"; }
# The head rides last, for the host's merge cache (the sentinel's open PRs).
t board-981-the-head-rides-last "abc123 - abc123" \
  "$(ht981_col 12 "$(ht981_pr false '[]' '[]' | jq -c '.headRefOid = "abc123"')") $(ht981_col 12 "$(ht981_pr false '[]' '[]')") $(ht981_col 12 "$(ht981_pr true '[]' '[]' | jq -c '.headRefOid = "abc123"')")"
t board-981-the-read-asks-for-the-head 1 "$(grep -c 'body,headRefOid' "$ROOT/shared/lib/host/wake.sh")"
t board-981-queued-run-is-pending pending "$(ht981_rv "[$HT981_SKIP,$HT981_GUARD,$HT981_QUEUED]")"
t board-981-passed-run-is-green green "$(ht981_rv "[$HT981_SKIP,$HT981_GUARD,$HT981_PASS]")"
t board-981-failed-run-is-red red "$(ht981_rv "[$HT981_GUARD,$HT981_FAIL]")"
t board-981-a-superseded-cancel-is-not-red green \
  "$(ht981_rv "[$(ht981_run ci ci-shell COMPLETED CANCELLED 2026-12-01T09:59:00Z),$HT981_PASS]")"
t board-981-status-pending pending "$(ht981_rv '[{"__typename":"StatusContext","context":"ext","state":"PENDING"}]')"
t board-981-status-expected pending "$(ht981_rv '[{"__typename":"StatusContext","context":"ext","state":"EXPECTED"}]')"
t board-981-skipped-only-is-not-run notrun "$(ht981_rv "[$HT981_SKIP]")"
t board-981-housekeeping-is-not-ci "notrun notrun" "$(ht981_rv "[$HT981_HKRUN]") $(ht981_rv "[$HT981_HKX]")"
# The coarse column reads housekeeping's cancelled run red; the reviewer's
# grade does not (the LOW the reviewer's context once read).
t board-981-coarse-red-is-not-the-reviewers "red green" \
  "$(ht981_col 8 "$(ht981_pr false "$HT981_Q" "[$HT981_GUARD,$HT981_HKX]")") $(ht981_rv "[$HT981_GUARD,$HT981_HKX]")"
# Every ready PR is graded: the builder's own gate holds its panel request
# on the same grade before any review is requested.
t board-981-a-ready-pr-without-requests-is-graded pending "$(ht981_rv "[$HT981_QUEUED]" false '[]')"
# Red first: a failed check beside a running one is the builder's work.
t board-981-red-before-pending red "$(ht981_rv "[$HT981_GUARD,$HT981_FAIL,$(ht981_run checks lint QUEUED '')]")"
# A head where nothing ran reads `none` once it is older than the gate's
# grace (the box has stopped waiting), so the context moves and a stopped
# box is woken for it; a fresh one still reads notrun.
t board-981-not-run-past-the-grace-is-none "none notrun" \
  "$(ht981_col 11 "$(ht981_pr false "$HT981_Q" "[$HT981_SKIP]" 2020-01-01T00:00:00Z)") $(ht981_col 11 "$(ht981_pr false "$HT981_Q" "[$HT981_SKIP]" "$(date -u +%Y-%m-%dT%H:%M:%SZ)")")"
t board-981-the-grace-is-the-gates "notrun" \
  "$(READY_CI_GRACE_SECONDS=999999999 ht981_col 11 "$(ht981_pr false "$HT981_Q" "[$HT981_SKIP]" 2020-01-01T00:00:00Z)")"
t board-981-a-draft-no-grade - "$(ht981_rv "[$HT981_QUEUED]" true)"
t board-981-the-check-column-is-red-or-ok ok "$(ht981_col 8 "$(ht981_pr false "$HT981_Q" "[$HT981_QUEUED]")")"
# #1061: the review column, from the board's GraphQL read (never the
# listing's oldest-hundred `reviews`): the newest review that asks something
# of the author, `!` while a reviewer's latest opinionated review requests
# changes at the head. Through the real jq, the read's own program.
ht1061_rv() { # reviews-nodes-json [opinionated-nodes-json] [pr-number] [requested-logins-json] [labels.conf] -> column 13 of PR 40
  ( HT1061_G="$(jq -cn --argjson r "$1" --argjson o "${2:-[]}" --argjson n "${3:-40}" --argjson q "${4:-[]}" --arg c "${5:-}" '{data:{repository:{discussions:{nodes:[]},
      object:(if $c == "" then null else {text:$c} end),
      pullRequests:{nodes:[{number:$n,author:{login:"AU"},headRefOid:"h2",reviews:{nodes:$r},latestOpinionatedReviews:{nodes:$o},
        reviewRequests:{nodes:[$q[] | {requestedReviewer:(if . == null then null else {__typename:"User",login:.} end)}]}}]}}}}')"
    wake_gh() { local a prev="" q=""; for a in "$@"; do [ "$prev" = --jq ] && q="$a"; prev="$a"; done
      case "$1" in
        pr) jq -r "$q" <<<"[$(ht981_pr false '[]' '[]' | jq -c '.headRefOid = "h2"')]" ;;
        api) jq -r "$q" <<<"$HT1061_G" ;;
      esac; }
    wake_board_rows o/r | awk '$1 == "P" { print $13 }' )
}
ht1061_r() { # state login at [type] [association] — one review node
  jq -cn --arg s "$1" --arg l "$2" --arg t "$3" --arg y "${4:-User}" --arg a "${5:-COLLABORATOR}" '{state:$s,submittedAt:$t,authorAssociation:$a,author:{__typename:$y,login:$l}}'
}
HT1061_CR="$(ht1061_r CHANGES_REQUESTED a 2026-10-24T09:00:00Z)"
HT1061_CM="$(ht1061_r COMMENTED b 2026-10-24T10:00:00Z)"
HT1061_AP="$(ht1061_r APPROVED a 2026-10-24T11:00:00Z)"
HT1061_BOT="$(ht1061_r COMMENTED copilot 2026-10-24T12:00:00Z Bot)"
HT1061_OWN="$(ht1061_r COMMENTED au 2026-10-24T12:00:00Z)"
HT1061_CLA="$(ht1061_r COMMENTED CLAassistant 2026-10-24T12:00:00Z)"
HT1061_OCR='[{"state":"CHANGES_REQUESTED","authorAssociation":"MEMBER","author":{"__typename":"User","login":"a"},"commit":{"oid":"h2"}}]'
t board-1061-no-review-is-a-dash - "$(WAKE_FLEET_LOGINS=" " WAKE_IGNORE=" " ht1061_rv '[]')"
t board-1061-the-newest-asking-review-rides "commented@2026-10-24T10:00:00Z" "$(ht1061_rv "[$HT1061_CR,$HT1061_CM]")"
t board-1061-changes-requested-rides "changes_requested@2026-10-24T09:00:00Z" "$(ht1061_rv "[$HT1061_CR]")"
# Out of order on the wire, newest by time.
t board-1061-the-newest-by-time "commented@2026-10-24T10:00:00Z" "$(ht1061_rv "[$HT1061_CM,$HT1061_CR]")"
t board-1061-changes-at-the-head-are-owed "commented@2026-10-24T10:00:00Z!" "$(ht1061_rv "[$HT1061_CR,$HT1061_CM]" "$HT1061_OCR")"
t board-1061-changes-at-an-old-head-are-not "commented@2026-10-24T10:00:00Z" "$(ht1061_rv "[$HT1061_CR,$HT1061_CM]" "${HT1061_OCR/h2/h1}")"
# An approval asks nothing: it never moves the column (a merge wakes).
t board-1061-an-approval-does-not-ride "commented@2026-10-24T10:00:00Z" \
  "$(ht1061_rv "[$HT1061_CR,$HT1061_CM,$HT1061_AP]" '[{"state":"APPROVED","commit":{"oid":"h2"}}]')"
# An outside App's comments, the author's own (a reply in a thread is a
# review), an ignored machine account's: none rides. The fleet's panel does.
t board-1061-an-outside-apps-comment-does-not-ride "commented@2026-10-24T10:00:00Z" "$(WAKE_FLEET_LOGINS=" " WAKE_IGNORE=" " ht1061_rv "[$HT1061_CM,$HT1061_BOT]")"
t board-1061-the-panels-app-rides "commented@2026-10-24T12:00:00Z" "$(WAKE_FLEET_LOGINS=" copilot " WAKE_IGNORE=" " ht1061_rv "[$HT1061_CM,$HT1061_BOT]")"
t board-1061-the-authors-own-does-not-ride "commented@2026-10-24T10:00:00Z" "$(ht1061_rv "[$HT1061_CM,$HT1061_OWN]")"
t board-1061-an-ignored-account-does-not-ride "commented@2026-10-24T10:00:00Z" "$(ht1061_rv "[$HT1061_CM,$HT1061_CLA]")"
t board-1061-the-ignore-list-is-the-fleets "commented@2026-10-24T12:00:00Z" "$(WAKE_FLEET_LOGINS=" " WAKE_IGNORE=" " ht1061_rv "[$HT1061_CM,$HT1061_CLA]")"
# Only those who may direct the work (#1061, N3): the repo's owner, an org
# member or a collaborator (OWNER, MEMBER, COLLABORATOR) or FLEET_HUMAN, whatever its standing; a
# CONTRIBUTOR's, a first-timer's or a stranger's review rides nowhere, nor
# does their changes-requested make changes owed.
for ht_a in CONTRIBUTOR FIRST_TIME_CONTRIBUTOR NONE MANNEQUIN; do
  t "board-1061-a-${ht_a,,}s-review-does-not-ride" "commented@2026-10-24T10:00:00Z" \
    "$(ht1061_rv "[$HT1061_CM,$(ht1061_r COMMENTED x 2026-10-24T12:00:00Z User "$ht_a"),$(ht1061_r CHANGES_REQUESTED y 2026-10-24T13:00:00Z User "$ht_a")]" \
       '[{"state":"CHANGES_REQUESTED","authorAssociation":"'"$ht_a"'","author":{"__typename":"User","login":"y"},"commit":{"oid":"h2"}}]')"
done
for ht_a in OWNER MEMBER COLLABORATOR; do
  t "board-1061-an-${ht_a,,}s-review-rides" "commented@2026-10-24T12:00:00Z" "$(ht1061_rv "[$HT1061_CM,$(ht1061_r COMMENTED x 2026-10-24T12:00:00Z User "$ht_a")]")"
done
t board-1061-the-human-rides-whatever-its-standing "commented@2026-10-24T12:00:00Z" \
  "$(WAKE_FLEET_LOGINS=" " WAKE_IGNORE=" " WAKE_HUMAN=boss ht1061_rv "[$HT1061_CM,$(ht1061_r COMMENTED Boss 2026-10-24T12:00:00Z User NONE)]")"
# A panel's review rides only once its round is whole (N4): no review request
# still open to one of the fleet's own — BUILDER.md's rounds answered whole.
# A request to someone else, or one GitHub cannot name, holds nothing.
HT1061_P1="$(ht1061_r COMMENTED panel-a 2026-10-24T12:00:00Z User NONE)"
HT1061_PCR='[{"state":"CHANGES_REQUESTED","authorAssociation":"NONE","author":{"__typename":"User","login":"panel-a"},"commit":{"oid":"h2"}}]'
t board-1061-a-partial-rounds-review-does-not-ride "commented@2026-10-24T10:00:00Z" \
  "$(WAKE_FLEET_LOGINS=" panel-a panel-b " WAKE_IGNORE=" " ht1061_rv "[$HT1061_CM,$HT1061_P1]" '[]' 40 '["Panel-B"]')"
t board-1061-a-partial-rounds-changes-are-not-owed "-" \
  "$(WAKE_FLEET_LOGINS=" panel-a panel-b " WAKE_IGNORE=" " ht1061_rv "[$(ht1061_r CHANGES_REQUESTED panel-a 2026-10-24T12:00:00Z User NONE)]" "$HT1061_PCR" 40 '["panel-b"]')"
t board-1061-a-whole-rounds-review-rides "commented@2026-10-24T12:00:00Z" \
  "$(WAKE_FLEET_LOGINS=" panel-a panel-b " WAKE_IGNORE=" " ht1061_rv "[$HT1061_CM,$HT1061_P1]" '[]' 40 '["someone",null]')"
t board-1061-a-whole-rounds-changes-are-owed "changes_requested@2026-10-24T12:00:00Z!" \
  "$(WAKE_FLEET_LOGINS=" panel-a panel-b " WAKE_IGNORE=" " ht1061_rv "[$(ht1061_r CHANGES_REQUESTED panel-a 2026-10-24T12:00:00Z User NONE)]" "$HT1061_PCR" 40)"
t board-1061-a-person-rides-in-a-partial-round "commented@2026-10-24T13:00:00Z" \
  "$(WAKE_FLEET_LOGINS=" panel-a panel-b " WAKE_IGNORE=" " ht1061_rv "[$HT1061_P1,$(ht1061_r COMMENTED x 2026-10-24T13:00:00Z User MEMBER)]" '[]' 40 '["panel-b"]')"
# The requests that hold a round are those open to the PR's panel (O3), the
# panel the builder's round_owed reads (conf.sh panel_for_repo): FLEET_BENCH
# when set, else the repository's labels.conf — its `panel[<author>]=` line,
# then its `panel=` line — else every fleet login. A request left open to a
# fleet login off the panel (an advisory look) holds nothing.
HT1061_PA="[$(ht1061_r CHANGES_REQUESTED panel-a 2026-10-24T12:00:00Z User NONE)]"
t board-1061-an-off-panel-request-holds-nothing "changes_requested@2026-10-24T12:00:00Z!" \
  "$(WAKE_FLEET_LOGINS=" panel-a builder-b " WAKE_PANEL="panel-a" WAKE_IGNORE=" " ht1061_rv "$HT1061_PA" "$HT1061_PCR" 40 '["builder-b"]')"
t board-1061-a-request-open-to-the-bench-holds "-" \
  "$(WAKE_FLEET_LOGINS=" panel-a builder-b " WAKE_PANEL="panel-a panel-b" WAKE_IGNORE=" " ht1061_rv "$HT1061_PA" "$HT1061_PCR" 40 '["panel-b"]')"
t board-1061-the-bench-wins-over-the-repos-panel "changes_requested@2026-10-24T12:00:00Z!" \
  "$(WAKE_FLEET_LOGINS=" panel-a builder-b " WAKE_PANEL="panel-a" WAKE_IGNORE=" " ht1061_rv "$HT1061_PA" "$HT1061_PCR" 40 '["builder-b"]' 'panel=panel-a,builder-b')"
t board-1061-the-repos-panel-line-holds "-" \
  "$(WAKE_FLEET_LOGINS=" panel-a builder-b " WAKE_PANEL="" WAKE_IGNORE=" " ht1061_rv "$HT1061_PA" "$HT1061_PCR" 40 '["Panel-C"]' $'# the panel\npanel=panel-a, panel-c\r\n')"
t board-1061-off-the-repos-panel-holds-nothing "changes_requested@2026-10-24T12:00:00Z!" \
  "$(WAKE_FLEET_LOGINS=" panel-a builder-b " WAKE_PANEL="" WAKE_IGNORE=" " ht1061_rv "$HT1061_PA" "$HT1061_PCR" 40 '["builder-b"]' $'panel=panel-a, panel-c')"
t board-1061-the-authors-panel-line-wins "changes_requested@2026-10-24T12:00:00Z!" \
  "$(WAKE_FLEET_LOGINS=" panel-a builder-b " WAKE_PANEL="" WAKE_IGNORE=" " ht1061_rv "$HT1061_PA" "$HT1061_PCR" 40 '["panel-c"]' $'panel=panel-a,panel-c\npanel[other]=panel-a\npanel[AU]=panel-a')"
t board-1061-no-panel-said-is-every-fleet-login "-" \
  "$(WAKE_FLEET_LOGINS=" panel-a builder-b " WAKE_PANEL="" WAKE_IGNORE=" " ht1061_rv "$HT1061_PA" "$HT1061_PCR" 40 '["builder-b"]' $'labels=x')"
t board-1061-a-commented-out-panel-line-is-no-panel "changes_requested@2026-10-24T12:00:00Z!" \
  "$(WAKE_FLEET_LOGINS=" panel-a builder-b " WAKE_PANEL="" WAKE_IGNORE=" " ht1061_rv "$HT1061_PA" "$HT1061_PCR" 40 '["builder-b"]' $'# panel=builder-b\npanel=panel-a')"
# ...nor another author's line that carries `panel=` past its start (Z16):
# only a line that starts `panel[<author>]=` or `panel=` is read.
rs_n=0
for rs_l in 'panel[other]=builder-b  # not the panel= line' 'panel[other]=builder-b,panel=y'; do
  rs_n=$((rs_n + 1))
  t "board-1061-a-panel-word-inside-another-line-is-no-panel-$rs_n" "changes_requested@2026-10-24T12:00:00Z!" \
    "$(WAKE_FLEET_LOGINS=" panel-a builder-b " WAKE_PANEL="" WAKE_IGNORE=" " ht1061_rv "$HT1061_PA" "$HT1061_PCR" 40 '["builder-b"]' "$rs_l"$'\npanel=panel-a')"
done
# A fleet login's review is judged as the fleet's, on the panel or off it
# (Z18): held while a request to the panel is open, whatever its standing.
t board-1061-an-off-panel-fleet-review-is-held-in-a-partial-round "-" \
  "$(WAKE_FLEET_LOGINS=" panel-a builder-b " WAKE_PANEL="panel-a" WAKE_IGNORE=" " ht1061_rv "[$(ht1061_r COMMENTED builder-b 2026-10-24T12:00:00Z User COLLABORATOR)]" '[]' 40 '["panel-a"]')"
t board-1061-the-read-asks-for-labels-conf 2 "$(grep -c "wake_review_conf_field)\"'" "$ROOT/shared/lib/host/wake.sh")"
t board-1061-the-read-asks-for-standing-and-requests 1 "$(grep -c 'authorAssociation author{__typename login}}} latestOpinionatedReviews(first:100){nodes{state authorAssociation author{__typename login} commit{oid}}} reviewRequests(' "$ROOT/shared/lib/host/wake.sh")"
# A PR the GraphQL read did not cover keeps `?` (never asleep in review).
t board-1061-a-pr-the-read-missed-is-unknown "?" "$(ht1061_rv "[$HT1061_CM]" '[]' 99)"
t board-1061-the-listing-reads-no-reviews 0 "$(grep -c 'body,headRefOid,reviews' "$ROOT/shared/lib/host/wake.sh")"
t board-1061-the-newest-hundred 1 "$(grep -c 'reviews(last:100)' "$ROOT/shared/lib/host/wake.sh")"
# The PR's issue (#1061): the claim on the board when there is one; of
# several, the one the PR names, else none (never a garbled list); a
# needs-human label counts on the PR's issue in its own repository only.
t review-issue-of-several-claims-the-one-named 59 "$(wake_review_issue me $'I 59 t claimed me\nI 60 t claimed me' 59 -)"
t review-issue-of-several-claims-unnamed-is-none - "$(wake_review_issue me $'I 59 t claimed me\nI 60 t claimed me' - -)"
declare -A ROWS=([o/r]='I 5 t ready -' [o/s]='I 60 t state:needs-human -')
t review-needs-human-another-repos-issue-is-not-the-prs 1 "$(wake_review_needs_human me o/r 60; echo $?)"
ROWS[o/r]='I 60 t state:needs-human -'
t review-needs-human-the-prs-own-issue 0 "$(wake_review_needs_human me o/r 60; echo $?)"
unset ROWS
# The body's first `Refs #N` rides last: the claimed issue's last fallback.
t board-1061-refs-rides-last "5 6 - -" "$(ht981_col 10 "$(ht981_pr false '[]' '[]' | jq -c '.body = "Closes #5, refs #6"')") $(ht981_col 14 "$(ht981_pr false '[]' '[]' | jq -c '.body = "Closes #5, refs #6"')") $(ht981_col 14 "$(ht981_pr false '[]' '[]' | jq -c '.body = "see prefs #6"')") $(ht981_col 14 "$(ht981_pr false '[]' '[]')")"
t board-read-asks-for-merge-state-and-checks 1 "$(grep -c 'json number,updatedAt,author,isDraft,reviewRequests,mergeable,statusCheckRollup' "$ROOT/shared/lib/host/wake.sh")"
# The attention label is the conf's too.
t attention-a-renamed-label-is-read 1 "$(LABEL_ATTENTION=atencion wake_reasons builder me o/r 'I 9 2026-10-23T10:00:00Z atencion me' | grep -c '^attention#o/r#9 ')"
t attention-the-default-name-is-not-read-when-renamed 0 "$(LABEL_ATTENTION=atencion wake_reasons builder me o/r 'I 9 2026-10-23T10:00:00Z attention me' | grep -c '^attention#')"

# ── crew tick, end to end: shims for box and gh, a real store ─────────────
# shellcheck source=shared/lib/platform.sh
source "$ROOT/shared/lib/platform.sh"
export CREW_PLATFORM_BOX_MIN
export XDG_CONFIG_HOME="$TMP/xdg-empty"
mkdir -p "$XDG_CONFIG_HOME"
CLI="$ROOT/cli/crew"
CONF="$TMP/conf"; SHIM="$TMP/shim"; STATE="$TMP/state"; HT_STATE="$STATE"; export HT_STATE
mkdir -p "$CONF" "$SHIM" "$STATE"
cp "$ROOT/examples/fleet.conf" "$ROOT/examples/notify-repos.txt" "$ROOT/examples/doctrine.conf" "$CONF/"
printf 'FLEET_REPO=o/r\n' >>"$CONF/fleet.conf"
cat >"$CONF/fleet.roster" <<'EOF'
alpha claude builder
beta  codex  reviewer
gamma claude triage
EOF
# The box shim: states in files, every call recorded, exec answers the three
# reads the tick makes (the full probe for a drain, .idle-ticks, the wake)
# and records what the wake wrote.
cat >"$SHIM/box" <<'EOF'
#!/usr/bin/env bash
set -u
cmd="${1:-}"; shift || true
state_of() { cat "$HT_STATE/$1.state" 2>/dev/null || echo stopped; }
case "$cmd" in
  --version|-V) printf 'box %s (/opt/box/versions/%s)\n' "$CREW_PLATFORM_BOX_MIN" "$CREW_PLATFORM_BOX_MIN" ;;
  list)
    if [ "${1:-}" = --json ]; then
      printf '['; sep=""
      for n in alpha beta gamma; do printf '%s{"name":"%s","state":"%s"}' "$sep" "$n" "$(state_of "$n")"; sep=,; done
      printf ']\n'
    else printf 'NAME\nalpha\nbeta\ngamma\n'; fi ;;
  info) printf '[{"name":"%s","status":"%s"}]\n' "$1" "$(state_of "$1")" ;;
  start) echo "start $1" >>"$HT_STATE/calls"; echo running >"$HT_STATE/$1.state" ;;
  # HT_DOWN_SLOW: a stop that takes a while, stamped as it begins (#1061).
  down)  echo "down $1" >>"$HT_STATE/calls"; [ "${HT_DOWN_FAIL:-}" != "$1" ] || exit 1
         [ -z "${HT_DOWN_SLOW:-}" ] || { date -u +%Y-%m-%dT%H:%M:%SZ >"$HT_STATE/$1.down-at"; sleep "$HT_DOWN_SLOW"; }
         echo stopped >"$HT_STATE/$1.state" ;;
  # box's incus passthrough (#898): a member's freeze, thaw and kill.
  incus)
    n="$1"; shift 2; echo "incus $n $*" >>"$HT_STATE/calls"
    case "$*" in
      pause) [ "$(state_of "$n")" = running ] || exit 1; echo frozen >"$HT_STATE/$n.state" ;;
      start) echo running >"$HT_STATE/$n.state" ;;
      "stop --force") echo stopped >"$HT_STATE/$n.state" ;;
    esac ;;
  exec)
    name="$1"; script="${*: -1}"
    case "$script" in *'---CREDENTIALS_SH---'*|*'---CREDENTIALS_REMOVE_SH---'*|*'---RELEASE_CLAIMS_SH---'*|*'duty/task-orders.txt'*) ;; *) cat >/dev/null ;; esac
    [ "$(state_of "$name")" = running ] || { echo "Error: instance is not running" >&2; exit 1; }
    case "$script" in
      true) exit 0 ;;
      # The task orders (#1013): the staged file is kept, the member's claims
      # answered from <box>.claims, each order recorded with its arguments
      # and answered with <box>.order-rc; a hard stop frees the lock.
      # <box>.putfail makes the staging fail; every staging is a `stage` call.
      *'duty/task-orders.txt'*)
        echo "stage $name" >>"$HT_STATE/calls"
        if [ -e "$HT_STATE/$name.putfail" ]; then cat >/dev/null; exit 1; fi
        cat >"$HT_STATE/$name.task-orders"; exit 0 ;;
      *'task-order.sh claims'*)
        echo "claims $name" >>"$HT_STATE/calls"
        [ ! -e "$HT_STATE/$name.claims-rc" ] || exit "$(cat "$HT_STATE/$name.claims-rc")"
        cat "$HT_STATE/$name.claims" 2>/dev/null; exit 0 ;;
      # <box>.stoprun-rc: a hard stop that fails (the run did not end).
      *'task-order.sh stop-run'*)
        echo "stoprun $name" >>"$HT_STATE/calls"
        if [ -e "$HT_STATE/$name.stoprun-rc" ]; then echo "the run holding the lock did not end"; exit "$(cat "$HT_STATE/$name.stoprun-rc")"; fi
        : >"$HT_STATE/$name.lock"; echo "run ended (hard stop)" ;;
      # The engine's protocol, asked explicitly; <box>.noengine is an older one.
      *'task-order.sh" version'*)
        echo "version $name" >>"$HT_STATE/calls"
        if [ -e "$HT_STATE/$name.noengine" ]; then echo absent; else echo "task-order 1"; fi; exit 0 ;;
      *'cat ~/duty/.unparked-done'*) cat "$HT_STATE/$name.unparked-done" 2>/dev/null; exit 0 ;;
      *'task-order.sh '*)
        args="${script#*task-order.sh }"; echo "order $name $args" >>"$HT_STATE/calls"
        set -- $args
        if [ -e "$HT_STATE/$name.order-out" ]; then cat "$HT_STATE/$name.order-out"; else echo "  $2#$3: done $1"; fi
        exit "$(cat "$HT_STATE/$name.order-rc" 2>/dev/null || echo 0)" ;;
      # A login removed (#898): the service arrives as stdin.
      *'---CREDENTIALS_REMOVE_SH---'*)
        IFS= read -r svc; echo "logout $name $svc" >>"$HT_STATE/calls"; echo "$svc: removed — the box has no login" ;;
      # An unhire's claims (#898): the repositories and labels arrive as stdin.
      *'---RELEASE_CLAIMS_SH---'*)
        cat >"$HT_STATE/$name.release-input"; echo "release $name" >>"$HT_STATE/calls"
        echo "  o/r#12: released — back to ready"; echo "released 1 kept 0" ;;
      # The credentials shell (#765): the header is logged, the secret kept
      # apart — it must arrive as stdin and nowhere else.
      *'---CREDENTIALS_EXPORT_SH---'*)
        if [ -f "$HT_STATE/$name.creds-export" ]; then cat "$HT_STATE/$name.creds-export"; else echo "CREDS1 - -"; fi; exit 0 ;;
      *'---CREDENTIALS_SH---'*)
        IFS= read -r header; cat >"$HT_STATE/$name.secret"
        echo "login $name $header" >>"$HT_STATE/calls"
        case "$header" in
          "gh token") echo "gh: set — logged in as dan-claude-bot" ;;
          "agent oauth-token") echo "agent: oauth-token set (claude) — it cannot be checked locally; the next session is the test" ;;
          *) echo "credentials: nothing set" >&2; exit 2 ;;
        esac ;;
      # Is it hired (the agent half of crew login asks first)?
      *'test -r ~/duty/conf/instance.conf'*)
        [ ! -e "$HT_STATE/$name.mute" ] || exit 1
        if [ -e "$HT_STATE/$name.unhired" ]; then echo unhired; else echo hired; fi ;;
      # The probe first: its file list names .idle-ticks and .wake-reason too.
      *'echo "::logstart"'*) echo "drain $name" >>"$HT_STATE/calls"; cat "$HT_STATE/$name.record" ;;
      *'.wake-reason'*) echo "wake $name $(printf '%s' "$script" | sed -n "s/.*printf '%s\\\\n' '\([^']*\)'.*/\1/p")" >>"$HT_STATE/calls" ;;
      # The live waits and due cuts a running box answers (#763 round 5).
      *'.release-due-*'*) echo "states $name" >>"$HT_STATE/calls"; cat "$HT_STATE/$name.live" 2>/dev/null; exit 0 ;;
      # A woken review sleeper's dwell restarts (#1061).
      # <box>.reset-fail: the reset does not land.
      # Made under the duty's lock: `idle-reset-locked` beside it (L2), and
      # tagged `0 woken`, the 0 no duty session wrote.
      *'printf "0 woken\n" >.idle-ticks'*) echo "idle-reset $name" >>"$HT_STATE/calls"
        case "$script" in *'flock -w '*' 9 || exit 1'*'.duty.lock'*|*'.duty.lock'*'flock -w '*' 9 || exit 1'*) echo "idle-reset-locked $name" >>"$HT_STATE/calls" ;; esac
        [ ! -e "$HT_STATE/$name.reset-fail" ] || exit 1; echo '0 woken' >"$HT_STATE/$name.idle" ;;
      # <box>.idle-fail: the count does not answer; <box>.idle-cut: the answer
      # is cut after the count. The running read (#1061, wake_review_idle_sh)
      # answers its probe on a line of its own: `busy` while <box>.lock names
      # a held lock or <box>.operator an operator's session, else `free`. The
      # box script itself is run for real in a fake HOME further down.
      *'.idle-ticks'*) [ ! -e "$HT_STATE/$name.idle-fail" ] || exit 1; cat "$HT_STATE/$name.idle" 2>/dev/null || echo 0
        [ ! -e "$HT_STATE/$name.idle-cut" ] || exit 0
        case "$script" in *'printf "%s\n%s\n" "$i" "$s"'*) ;; *) exit 0 ;; esac
        case "$script" in
          *'.operator-session.'*'flock -n ~/duty/.duty.lock true'*'|| s=busy'*)
            if [ -s "$HT_STATE/$name.lock" ] || [ -e "$HT_STATE/$name.operator" ]; then echo busy; else echo free; fi ;;
          *'flock -n ~/duty/.duty.lock true'*'|| s=busy'*) if [ -s "$HT_STATE/$name.lock" ]; then echo busy; else echo free; fi ;;
          *) echo free ;;
        esac ;;
      # The live ledger read a running box answers (#763 round 4).
      *'.seen-'*) echo "ledger $name" >>"$HT_STATE/calls"; cat "$HT_STATE/$name.ledger" 2>/dev/null ;;
      # The busy probe the stop path makes: `<box>.lock` names a held lock.
      *'flock -n "$lock" true'*) echo "probe $name" >>"$HT_STATE/calls"; [ ! -e "$HT_STATE/$name.probe-mute" ] || exit 0
        # An operator's floor session (#1061): <box>.operator, read only by a
        # probe that asks for it.
        case "$script" in *'.operator-session.'*) [ ! -e "$HT_STATE/$name.operator" ] || { echo "busy -1"; exit 0; } ;; esac
        if [ -s "$HT_STATE/$name.lock" ]; then echo "busy $(cat "$HT_STATE/$name.lock")"; else echo "idle 0"; fi ;;
      *'CREW-FLOOR-PAUSED'*)
        echo "crontab $name" >>"$HT_STATE/calls"
        # Which way, for the tests that need it (#1013): its own log line.
        case "$script" in *'---PAUSE_SH---'*) echo "cron-pause $name" >>"$HT_STATE/calls" ;; *) echo "cron-resume $name" >>"$HT_STATE/calls" ;; esac
        echo "paused 1" ;;
      # The wake's re-stage (#886): bxput's writes, the seed sweep, then the
      # in-box convergence, which says a diverged copy when told to.
      *'.crew-stage.XXXXXX'*) cat >/dev/null; exit 0 ;;
      *'rm -rf ~/duty/.crew-seed-agents'*) exit 0 ;;
      *'registry-sync.sh'*) echo "restage $name" >>"$HT_STATE/calls"
        [ ! -e "$HT_STATE/$name.diverged" ] || echo "crew: $name: repos.txt diverged from its last transported value — LEFT UNCHANGED" ;;
      *) exit 1 ;;
    esac ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$SHIM/box"
# The gh shim: the board, per fixture file; a missing fixture is an API failure.
cat >"$SHIM/gh" <<'EOF'
#!/usr/bin/env bash
case "$1 $2" in
  "auth status") [ -z "${HT_GH_DEAD:-}" ] || exit 1; exit 0 ;;
  "issue list") cat "$HT_STATE/board.issues" 2>/dev/null || exit 1 ;;
  "pr list")    cat "$HT_STATE/board.prs" 2>/dev/null || { echo "GraphQL: Resource not accessible by integration (repository.pullRequests.nodes.0.statusCheckRollup.nodes.0)" >&2; exit 1; } ;;
  "api graphql") cat "$HT_STATE/board.discs" 2>/dev/null || exit 1 ;;
  *) exit 1 ;;
esac
EOF
chmod +x "$SHIM/gh"
ht_board() {  # ht_board <issues> <prs> <discs>
  printf '%s\n' "$1" >"$HT_STATE/board.issues"; printf '%s\n' "$2" >"$HT_STATE/board.prs"; printf '%s\n' "$3" >"$HT_STATE/board.discs"
}
# The host the scheduler weighs (#935): fixed, so the suite reads the same on
# any machine — 64 GiB, all of it available, 16 CPUs — and its own state dir.
export CREW_HOST_MEM_BYTES=$((64 * 1024 ** 3)) CREW_HOST_MEM_AVAILABLE_BYTES=$((64 * 1024 ** 3)) CREW_HOST_CPUS=16
export CREW_HOST_STATE_DIR="$TMP/hoststate"
run_crew() { env CREW_CONFIG_DIR="$CONF" HT_STATE="$STATE" PATH="$SHIM:$PATH" bash "$CLI" "$@"; }
capture() { OUT="$(run_crew "$@" 2>&1)"; RC=$?; [ -z "${HT_DEBUG:-}" ] || printf "### crew %s (rc %s)\n%s\n" "$*" "$RC" "$OUT" >>"$HT_DEBUG"; }
calls() { grep -c "^$1" "$STATE/calls" 2>/dev/null || true; }
# A record that lands alpha's identity and an empty ledger in the store.
ht_record() {  # ht_record <box> <login> [ledger-line] [idle-ticks]
  {
    printf '::engine 9.9.9\n::integrity current\n::agent claude\n::uptime 1\n::now 2026-10-23T12:00:00Z\n'
    printf '::tickhealthstart\n::tickhealthend\n::tickage 30\n::gh nofail\n::vendor nofail\n::suppression \n::limitdropped 0\n::limitstart\n::limitend\n::cron 1\n::paused 0\n::vitals \n'
    printf '::logstart\n2026-10-23T11:00:00Z duty run start\n%s::logend\n' "${HT_LOG_LINE:+2026-10-23T11:00:01Z $HT_LOG_LINE
}"
    printf '::statefiles .identity .seen-build%s%s\n::filestart .identity\n%s\n::fileend\n' "${4:+ .idle-ticks}" "${HT_EXTRA_FILE:+ $HT_EXTRA_FILE}" "$2"
    printf '::filestart .seen-build\n%s\n::fileend\n' "${3:-}"
    [ -z "${4:-}" ] || printf '::filestart .idle-ticks\n%s\n::fileend\n' "$4"
    [ -z "${HT_EXTRA_FILE:-}" ] || printf '::filestart %s\n%s\n::fileend\n' "$HT_EXTRA_FILE" "$HT_EXTRA_BODY"
    if [ -n "${HT_LOG_LINE:-}" ]; then
      printf '::logfrom 1\n::logtotal 2\n::filestart duty.log\n2026-10-23T11:00:00Z duty run start\n2026-10-23T11:00:01Z %s\n::fileend\n' "$HT_LOG_LINE"
    else
      printf '::logfrom 1\n::logtotal 1\n::filestart duty.log\n2026-10-23T11:00:00Z duty run start\n::fileend\n'
    fi
  } >"$STATE/$1.record"
  CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" ingest --box "$1" <"$STATE/$1.record" >/dev/null
}
CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" init >/dev/null
ht_record alpha dan-claude-bot
ht_record beta codex-bot
ht_record gamma triage-bot
ht_board 'I 12 2026-10-23T10:00:00Z ready -' 'P 20 2026-10-23T11:00:00Z someone 0 codex-bot' 'D 5 2026-10-23T06:00:00Z'
printf 'FLEET_MAX_RUNNING=2\nIDLE_TICKS_BEFORE_STOP=2\nHOST_TICK_READY_S=10\n' >>"$CONF/fleet.conf"

# (1) a first tick: the builder has a ready issue, the reviewer a request, triage the board
: >"$STATE/calls"
capture tick
t tick-exits-0 0 "$RC"
t tick-starts-the-builder-for-the-ready-issue 1 "$(grep -c 'alpha: starting why=ready#o/r#12' <<<"$OUT")"
t tick-starts-the-reviewer-for-its-request 1 "$(grep -c 'beta: starting why=review#o/r#20' <<<"$OUT")"
t tick-holds-triage-at-the-cap 1 "$(grep -c 'gamma: held — 2 of 2 boxes running; why=board#o/r' <<<"$OUT")"
t tick-started-two-boxes 2 "$(calls 'start ')"
t tick-hands-each-box-its-why "wake alpha ready#o/r#12|wake beta review#o/r#20" "$(grep '^wake ' "$STATE/calls" | sort | paste -sd'|' -)"
t tick-records-the-digest-for-the-woken 2 "$(find "$CONF/store/wake" -name 'alpha.o_r.digest' -o -name 'beta.o_r.digest' | wc -l | tr -d ' ')"
t tick-does-not-record-the-held-members-digest 0 "$(find "$CONF/store/wake" -name 'gamma.*' | wc -l | tr -d ' ')"
t tick-summary-line 1 "$(grep -c '^tick: started 2, woke 0, held 1, stopped 0, vetoed 0, nothing-for 0; running 2 of 2$' <<<"$OUT")"

# (2) the board did not move: nothing starts, nothing wakes; idle boxes stop
: >"$STATE/calls"
printf '2\n' >"$STATE/alpha.idle"; printf '1\n' >"$STATE/beta.idle"
capture tick
t tick-an-unchanged-board-restarts-nobody-who-saw-it 0 "$(( $(calls 'start alpha') + $(calls 'start beta') ))"
t tick-an-idle-box-is-drained-then-stopped "drain alpha|down alpha" "$(grep -E '^(drain|down) ' "$STATE/calls" | paste -sd'|' -)"
t tick-a-box-under-the-threshold-stays "1" "$(grep -c 'beta: idle 1/2' <<<"$OUT")"
t tick-the-held-member-starts-once-there-is-room 1 "$(grep -c 'gamma: starting why=board#o/r' <<<"$OUT")"

# (3) the store's memory vetoes: alpha has seen #12 at its timestamp
ht_board 'I 12 2026-10-23T10:00:00Z ready -' '' ''
ht_record alpha dan-claude-bot 'o/r#12 2026-10-23T10:00:00Z'
rm -f "$CONF/store/wake"/alpha.*; echo stopped >"$STATE/alpha.state"
: >"$STATE/calls"
capture tick
t tick-a-seen-item-is-vetoed-and-named 1 "$(grep -c 'alpha: veto ready#o/r#12:seen' <<<"$OUT")"
t tick-a-vetoed-member-is-not-started 0 "$(calls 'start alpha')"

# (4) a member's intent (#898): the tick obeys it and nothing else.
ht_board 'I 13 2026-10-23T13:00:00Z ready -' '' ''
rm -f "$CONF/store/wake"/alpha.*
echo stopped >"$STATE/alpha.state"
capture stop alpha
t stop-exits-0 0 "$RC"
t stop-writes-the-intent stopped "$(cut -d' ' -f1 "$CONF/store/intent/alpha" 2>/dev/null)"
t stop-on-a-stopped-box-says-held 1 "$(grep -c 'alpha: held (stopped) — the host tick will not start it' <<<"$OUT")"
: >"$STATE/calls"
capture tick
t tick-never-starts-a-stopped-member 1 "$(grep -c 'alpha: stopped by the operator — left alone' <<<"$OUT")"
t tick-stopped-member-start-count 0 "$(calls 'start alpha')"
t tick-stopped-member-board-is-not-marked-seen 0 "$(find "$CONF/store/wake" -name 'alpha.*' | wc -l | tr -d ' ')"
capture status
t status-leads-with-the-hold 1 "$(grep -c 'alpha .*stopped by operator — Start lifts it' <<<"$OUT")"
: >"$STATE/calls"
capture start alpha
t start-exits-0 0 "$RC"
t start-lifts-the-intent no "$([ -e "$CONF/store/intent/alpha" ] && echo yes || echo no)"
t start-brings-the-box-up 1 "$(calls 'start alpha')"
t start-restores-its-crontab 1 "$(calls 'crontab alpha')"
t start-starts-no-session 0 "$(calls 'wake alpha')"
# A legacy pause marker (pre-#898) holds as a stop, and resume lifts it.
echo stopped >"$STATE/alpha.state"; mkdir -p "$CONF/store/paused"; date -u '+%Y-%m-%dT%H:%M:%SZ' >"$CONF/store/paused/alpha"
: >"$STATE/calls"
capture tick
t tick-a-legacy-pause-marker-holds-as-stopped 1 "$(grep -c 'alpha: stopped by the operator — left alone' <<<"$OUT")"
capture resume alpha
t resume-on-a-legacy-stop-is-start 1 "$(grep -c 'alpha: it is stopped, not paused — resuming it is Start' <<<"$OUT")"
t resume-on-a-legacy-stop-removes-the-marker no "$([ -e "$CONF/store/paused/alpha" ] && echo yes || echo no)"
# A graceful stop on a member mid-run: it finishes, then the tick stops it.
echo running >"$STATE/alpha.state"; printf 'held 40\n' >"$STATE/alpha.lock"; : >"$STATE/calls"
capture stop alpha
t stop-mid-run-is-stopping 1 "$(grep -c 'alpha: stopping — it finishes the run it is in' <<<"$OUT")"
t stop-mid-run-records-stopping stopping "$(cut -d' ' -f4 "$CONF/store/intent/alpha")"
t stop-mid-run-comments-its-crontab 1 "$(calls 'crontab alpha')"
t stop-mid-run-does-not-stop-the-box 0 "$(calls 'down alpha')"
: >"$STATE/calls"
capture tick
t tick-a-stopping-member-finishes-its-run 1 "$(grep -c 'alpha: stopped — finishing the run it is in' <<<"$OUT")"
t tick-a-stopping-member-is-not-stopped-mid-run 0 "$(calls 'down alpha')"
: >"$STATE/alpha.lock"; : >"$STATE/calls"
capture tick
t tick-a-stopping-member-is-drained-and-stopped-once-idle "drain alpha|down alpha" "$(grep -E '^(drain|down) alpha' "$STATE/calls" | paste -sd'|' -)"
t tick-the-stopping-flag-is-cleared stopped "$(cut -d' ' -f1,4 "$CONF/store/intent/alpha" | tr -d ' ')"
t tick-a-stopped-member-stays-held-after 1 "$([ -e "$CONF/store/intent/alpha" ] && echo 1 || echo 0)"
# --force ends the run now.
rm -f "$CONF/store/intent/alpha"; echo running >"$STATE/alpha.state"; printf 'held 40\n' >"$STATE/alpha.lock"; : >"$STATE/calls"
capture stop alpha --force
t stop-force-ends-the-run-now-with-incus-stop-force 1 "$(calls 'incus alpha stop --force')"
t stop-force-execs-nothing-into-the-box-first 0 "$(( $(calls 'crontab alpha') + $(calls 'drain alpha') + $(calls 'probe alpha') ))"
t stop-force-says-so 1 "$(grep -c 'alpha: stopped (force) — its session ended where it stood' <<<"$OUT")"
t stop-force-leaves-it-held stopped "$(cut -d' ' -f1,4 "$CONF/store/intent/alpha" | tr -d ' ')"
# A graceful stop that does not take never becomes a kill (#486 D1).
rm -f "$CONF/store/intent/alpha"; echo running >"$STATE/alpha.state"; : >"$STATE/alpha.lock"; : >"$STATE/calls"
HT_DOWN_FAIL=alpha capture stop alpha
t stop-a-graceful-stop-that-fails-is-said 1 "$(grep -c "alpha: stop FAILED — it did not stop gracefully; 'crew stop alpha --force' ends it" <<<"$OUT")"
t stop-a-graceful-stop-that-fails-never-forces 0 "$(calls 'incus alpha')"
t stop-a-graceful-stop-that-fails-still-holds stopped "$(cut -d' ' -f1 "$CONF/store/intent/alpha")"
# A paused member is thawed, then stopped gracefully.
rm -f "$CONF/store/intent/alpha"; echo frozen >"$STATE/alpha.state"; : >"$STATE/calls"
capture stop alpha
t stop-a-paused-member-is-thawed-then-stopped-gracefully "incus alpha start|down alpha" "$(grep -E '^(incus alpha|down alpha)' "$STATE/calls" | paste -sd'|' -)"
: >"$STATE/alpha.lock"
# Pause freezes a running member; resume thaws the same session.
rm -f "$CONF/store/intent/alpha"; echo running >"$STATE/alpha.state"; : >"$STATE/calls"
capture pause alpha
t pause-exits-0 0 "$RC"
t pause-freezes-the-box 1 "$(calls 'incus alpha pause')"
t pause-writes-the-intent paused "$(cut -d' ' -f1 "$CONF/store/intent/alpha")"
echo stopped >"$STATE/beta.state"
capture pause beta
t pause-refuses-a-stopped-member 1 "$RC"
t pause-on-a-stopped-member-says-why 1 "$(grep -c 'only a running member can be paused' <<<"$OUT")"
: >"$STATE/calls"
capture tick
t tick-leaves-a-paused-member-frozen 1 "$(grep -c 'alpha: paused since .* — left frozen' <<<"$OUT")"
t tick-a-frozen-member-is-not-thawed-or-stopped 0 "$(( $(calls 'incus alpha start') + $(calls 'down alpha') ))"
capture status
t status-a-frozen-member-reads-paused 1 "$(grep -c 'alpha *paused .*paused by operator since' <<<"$OUT")"
capture resume alpha
t resume-thaws-the-box 1 "$(calls 'incus alpha start')"
t resume-lifts-the-intent no "$([ -e "$CONF/store/intent/alpha" ] && echo yes || echo no)"
t resume-says-the-session-continues 1 "$(grep -c 'alpha: resumed — its session continues where it was' <<<"$OUT")"
# A freeze lost to a host restart: the box is stopped, the member held as stopped.
capture pause alpha
echo stopped >"$STATE/alpha.state"; : >"$STATE/calls"
capture tick
t tick-a-lost-freeze-is-said 1 "$(grep -c 'alpha: paused, but the box is stopped — its frozen state did not survive' <<<"$OUT")"
t tick-a-lost-freeze-holds-as-stopped stopped "$(cut -d' ' -f1 "$CONF/store/intent/alpha")"
t tick-a-lost-freeze-is-not-started 0 "$(calls 'start alpha')"
rm -f "$CONF/store/intent/alpha"
# A frozen box counts toward the cap: it keeps its memory.
printf 'FLEET_MAX_RUNNING=1\n' >>"$CONF/fleet.conf"
echo frozen >"$STATE/alpha.state"; printf 'paused 2026-10-23T12:00:00Z op\n' >"$CONF/store/intent/alpha"
echo stopped >"$STATE/beta.state"; echo stopped >"$STATE/gamma.state"
ht_board 'P 22 2026-10-23T16:30:00Z someone 0 codex-bot' '' ''
rm -f "$CONF/store/wake"/beta.*; : >"$STATE/calls"
capture tick
t tick-a-frozen-member-holds-its-place-on-the-cap 1 "$(grep -c 'beta: held — 1 of 1 boxes running' <<<"$OUT")"
printf 'FLEET_MAX_RUNNING=2\n' >>"$CONF/fleet.conf"
rm -f "$CONF/store/intent/alpha"; echo stopped >"$STATE/alpha.state"
# Unhire: claims back as the member, disarmed, stopped, kept; hire brings it back.
echo running >"$STATE/alpha.state"; : >"$STATE/calls"
# Its task orders and hold go with its claims (#1013).
mkdir -p "$CONF/store/tasks" "$CONF/store/hold"
printf 'o/r#12 2026-10-23T12:00:00Z op\n' >"$CONF/store/tasks/alpha.parked"; printf 'no-new-claims x op\n' >"$CONF/store/hold/alpha"
# ...and its review sleep's record (#1061).
mkdir -p "$CONF/store/in-review" "$CONF/store/in-review-seen"; printf 'o/r#61 2026-10-24T11:00:00Z 60 ok/ok/-\n' >"$CONF/store/in-review/alpha"
printf '2026-10-24T11:00:00Z\n2026-10-24T11:00:00Z\n' >"$CONF/store/in-review-seen/alpha"
capture unhire alpha
t unhire-forgets-its-task-orders 0 "$(find "$CONF/store/tasks" -name 'alpha.*' | wc -l | tr -d ' ')"
t unhire-forgets-its-review-sleep "no no" "$([ -e "$CONF/store/in-review/alpha" ] && echo yes || echo no) $([ -e "$CONF/store/in-review-seen/alpha" ] && echo yes || echo no)"
t unhire-lifts-its-hold no "$([ -e "$CONF/store/hold/alpha" ] && echo yes || echo no)"
t unhire-exits-0 0 "$RC"
t unhire-hands-the-claims-back 1 "$(calls 'release alpha')"
t unhire-reads-the-fleets-repositories-and-labels "o/r|--|claimed ready" "$(paste -sd'|' "$STATE/alpha.release-input")"
t unhire-says-each-release 1 "$(grep -c 'alpha: o/r#12: released — back to ready' <<<"$OUT")"
t unhire-disarms-and-stops "crontab alpha|drain alpha|down alpha" "$(grep -E '^(crontab|drain|down) alpha' "$STATE/calls" | paste -sd'|' -)"
t unhire-writes-off-duty off-duty "$(cut -d' ' -f1,4 "$CONF/store/intent/alpha" | tr -d ' ')"
: >"$STATE/calls"
capture tick
t tick-never-starts-an-off-duty-member 1 "$(grep -c 'alpha: off-duty by the operator — left alone' <<<"$OUT")"
capture start alpha
t start-refuses-an-off-duty-member 1 "$RC"
t start-on-off-duty-names-hire 1 "$(grep -c "crew hire alpha" <<<"$OUT")"
: >"$STATE/calls"
capture unhire alpha
t unhire-an-off-duty-member-is-a-no-op 1 "$(grep -c 'alpha: off duty already' <<<"$OUT")"
t unhire-again-starts-nothing 0 "$(( $(calls 'start alpha') + $(calls 'release alpha') ))"
capture up
t up-leaves-an-off-duty-member-alone 1 "$(grep -c 'alpha: off-duty by the operator — left alone' <<<"$OUT")"
# A stopped member unhired is started once, to hand its claims back as itself.
rm -f "$CONF/store/intent/alpha"; echo stopped >"$STATE/alpha.state"; : >"$STATE/calls"
capture unhire alpha --logout
t unhire-a-stopped-member-starts-it-once "start alpha|crontab alpha|release alpha" "$(grep -E '^(start|crontab|release) alpha' "$STATE/calls" | paste -sd'|' -)"
t unhire-logout-removes-every-login "logout alpha agent|logout alpha gh|logout alpha tg" "$(grep '^logout alpha' "$STATE/calls" | sort | paste -sd'|' -)"
t unhire-ends-stopped stopped "$(cat "$STATE/alpha.state")"
rm -f "$CONF/store/intent/alpha" "$CONF/store/logout"/alpha.*
# Logout: the login removed from a running box; the tick does not wake it.
echo running >"$STATE/alpha.state"; : >"$STATE/calls"
capture logout alpha agent
t logout-exits-0 0 "$RC"
t logout-removes-the-login-from-the-box 1 "$(calls 'logout alpha agent')"
t logout-records-it applied "$(cut -d' ' -f2 "$CONF/store/logout/alpha.agent")"
ht_board 'I 17 2026-10-23T17:00:00Z ready -' '' ''
rm -f "$CONF/store/wake"/alpha.*; printf '0\n' >"$STATE/alpha.idle"; : >"$STATE/calls"
capture tick
t tick-a-member-with-no-agent-login-is-not-woken 1 "$(grep -c 'alpha: no agent login (removed by the operator) — not woken' <<<"$OUT")"
t tick-no-wake-without-a-login 0 "$(calls 'wake alpha')"
t tick-its-board-stays-unread 0 "$(find "$CONF/store/wake" -name 'alpha.*' | wc -l | tr -d ' ')"
# A login on a stopped box is owed, and applied at its next start.
rm -f "$CONF/store/logout"/alpha.*; echo stopped >"$STATE/alpha.state"; : >"$STATE/calls"
capture logout alpha gh
t logout-on-a-stopped-box-is-owed owed "$(cut -d' ' -f2 "$CONF/store/logout/alpha.gh")"
t logout-on-a-stopped-box-touches-nothing 0 "$(calls 'logout alpha')"
capture start alpha
t start-applies-an-owed-logout-first 1 "$(calls 'logout alpha gh')"
t start-marks-the-owed-logout-applied applied "$(cut -d' ' -f2 "$CONF/store/logout/alpha.gh")"
rm -f "$CONF/store/logout"/alpha.* "$CONF/store/intent"/*
echo stopped >"$STATE/alpha.state"
ht_board 'I 13 2026-10-23T13:00:00Z ready -' '' ''

# (4b) a member's task (#1013): park, unpark, cancel, finish — the member on duty.
rm -f "$CONF/store/intent"/* "$STATE/alpha.lock" "$STATE/alpha.order-rc" "$STATE/alpha.claims-rc"
echo running >"$STATE/alpha.state"; : >"$STATE/calls"
printf 'o/r#12\n' >"$STATE/alpha.claims"
CREW_ACTOR=op capture park alpha
t park-exits-0 0 "$RC"
t park-reads-the-members-claims-in-its-box 1 "$(calls 'claims alpha')"
t park-an-idle-member-finishes-at-once "order alpha park o/r 12 op alpha" "$(grep '^order alpha' "$STATE/calls")"
t park-records-the-claim-parked "o/r#12 op" "$(cut -d' ' -f1,3 "$CONF/store/tasks/alpha.parked")"
t park-leaves-no-order-standing no "$([ -e "$CONF/store/tasks/alpha.order" ] && echo yes || echo no)"
t park-stages-the-parked-claim 1 "$(grep -cx 'parked o/r#12' "$STATE/alpha.task-orders")"
t park-pauses-then-rearms-the-crontab 2 "$(calls 'crontab alpha')"
t park-says-the-member-takes-other-work 1 "$(grep -c "alpha: parked o/r#12 — set aside, still its own; it takes other work on its next tick" <<<"$OUT")"
t park-keeps-the-member-on-duty no "$([ -e "$CONF/store/intent/alpha" ] && echo yes || echo no)"
capture park alpha o/r#12
t park-a-parked-claim-is-a-no-op 1 "$(grep -c 'alpha: o/r#12 is parked already' <<<"$OUT")"
# A new claim beside the parked one is the current one; a busy run is let end.
printf 'o/r#12\no/r#14\n' >"$STATE/alpha.claims"; printf '40\n' >"$STATE/alpha.lock"; : >"$STATE/calls"
capture park alpha
t park-a-busy-member-exits-0 0 "$RC"
t park-takes-the-claim-not-parked "park o/r#14" "$(cut -d' ' -f1,2 "$CONF/store/tasks/alpha.order")"
t park-a-busy-member-waits-for-its-run 1 "$(grep -c 'alpha: parking o/r#14 — the run it is in ends first (busy), by .* at the latest' <<<"$OUT")"
t park-a-busy-member-is-not-finished-yet 0 "$(calls 'order alpha')"
t park-under-way-is-staged-parked "parked o/r#12|parked o/r#14" "$(grep '^parked' "$STATE/alpha.task-orders" | paste -sd'|' -)"
capture park alpha
t park-a-second-order-is-refused 1 "$RC"
t park-a-second-order-names-the-first 1 "$(grep -c 'a park of o/r#14 is already under way' <<<"$OUT")"
: >"$STATE/calls"
capture tick
t tick-an-order-under-way-is-said 1 "$(grep -c 'alpha: parking o/r#14 — the run it is in ends first' <<<"$OUT")"
t tick-an-order-under-way-wakes-nothing-else 0 "$(calls 'wake alpha')"
t tick-an-order-under-way-is-not-ended-before-its-deadline 0 "$(calls 'stoprun alpha')"
# Past its deadline the run is ended (the hard stop), and the order finished.
read -r v r ts a _ <"$CONF/store/tasks/alpha.order"; printf '%s %s %s %s 1\n' "$v" "$r" "$ts" "$a" >"$CONF/store/tasks/alpha.order"
: >"$STATE/calls"
capture tick
t tick-past-the-deadline-is-a-hard-stop-then-the-finish "stoprun alpha|order alpha park o/r 14" "$(grep -E '^(stoprun|order) alpha' "$STATE/calls" | cut -d' ' -f1-5 | paste -sd'|' -)"
t tick-the-hard-stop-is-said 1 "$(grep -c 'alpha: the park of o/r#14 is past its deadline — ending the run it is in (a hard stop); its work is saved' <<<"$OUT")"
t tick-two-claims-parked "o/r#12 o/r#14" "$(cut -d' ' -f1 "$CONF/store/tasks/alpha.parked" | paste -sd' ' -)"
# With every claim parked there is no current one to cancel or park.
: >"$STATE/calls"
capture cancel alpha
t cancel-with-no-current-claim-is-refused 1 "$RC"
t cancel-names-the-parked-ones 1 "$(grep -c 'alpha holds no current claim to cancel — its parked claims: o/r#12 o/r#14' <<<"$OUT")"
# Two current claims: the operator names one.
printf 'o/r#12\no/r#14\no/r#20\no/r#21\n' >"$STATE/alpha.claims"
capture park alpha
t park-two-current-claims-asks-which 1 "$(grep -c 'alpha holds 2 claims: o/r#20 o/r#21 — name the one' <<<"$OUT")"
capture park alpha o/r#99
t park-a-claim-not-its-own-is-refused 1 "$(grep -c 'o/r#99 is not alpha.s claim' <<<"$OUT")"
capture park alpha nonsense
t park-a-malformed-claim-is-a-usage-error 2 "$RC"
# Cancelling a PARKED claim ends no run: it has no deadline, and waits for one.
printf 'o/r#12\no/r#14\n' >"$STATE/alpha.claims"; printf '40\n' >"$STATE/alpha.lock"; : >"$STATE/calls"
capture cancel alpha o/r#12 --force
t cancel-a-parked-claim-never-hard-stops "cancel o/r#12 0" "$(cut -d' ' -f1,2,5 "$CONF/store/tasks/alpha.order")"
: >"$STATE/alpha.lock"
capture tick
t tick-finishes-the-cancel-once-idle "order alpha cancel o/r 12" "$(grep '^order alpha' "$STATE/calls" | cut -d' ' -f1-5)"
t cancel-drops-the-claim-from-the-parked "o/r#14" "$(cut -d' ' -f1 "$CONF/store/tasks/alpha.parked" | paste -sd' ' -)"
# A board step that fails leaves the order standing; the tick tries again.
printf 'o/r#14\no/r#30\n' >"$STATE/alpha.claims"; printf '1\n' >"$STATE/alpha.order-rc"; : >"$STATE/calls"
capture cancel alpha
t cancel-a-failed-finish-exits-1 1 "$RC"
t cancel-a-failed-finish-is-said 1 "$(grep -c 'alpha: the cancel of o/r#30: it did not finish (1 of 3) — the host tick tries again' <<<"$OUT")"
t cancel-a-failed-finish-keeps-the-order "cancel o/r#30" "$(cut -d' ' -f1,2 "$CONF/store/tasks/alpha.order")"
t cancel-under-way-is-staged-parked 1 "$(grep -cx 'parked o/r#30' "$STATE/alpha.task-orders")"
rm -f "$STATE/alpha.order-rc"; : >"$STATE/calls"
capture tick
t tick-retries-a-failed-finish 1 "$(calls 'order alpha cancel o/r 30')"
t tick-a-finished-cancel-is-said 1 "$(grep -c 'alpha: cancelled o/r#30 — handed back to the board; it stays on duty' <<<"$OUT")"
# Unpark: the next work, staged, said on the board, woken for.
: >"$STATE/calls"
capture unpark alpha
t unpark-exits-0 0 "$RC"
t unpark-takes-the-one-parked "o/r#14" "$(cut -d' ' -f1 "$CONF/store/tasks/alpha.next")"
t unpark-empties-the-parked no "$([ -e "$CONF/store/tasks/alpha.parked" ] && echo yes || echo no)"
t unpark-stages-the-next-work 1 "$(grep -c '^next o/r#14 ' "$STATE/alpha.task-orders")"
t unpark-tells-the-board 1 "$(calls 'order alpha unpark o/r 14')"
t unpark-wakes-the-member-for-it 1 "$(calls 'wake alpha unpark#o/r#14')"
capture unpark alpha
t unpark-with-nothing-parked-is-refused 1 "$RC"
# Parking it again drops the unpark.
printf 'o/r#14\n' >"$STATE/alpha.claims"
capture park alpha
t park-again-drops-the-next no "$([ -e "$CONF/store/tasks/alpha.next" ] && echo yes || echo no)"
# An engine without the orders, asked explicitly: nothing is changed.
printf 'o/r#14\no/r#40\n' >"$STATE/alpha.claims"; : >"$STATE/alpha.noengine"; : >"$STATE/calls"
capture park alpha
t park-an-old-engine-is-refused 1 "$RC"
t park-an-old-engine-asks-its-version 1 "$(calls 'version alpha')"
t park-an-old-engine-changes-nothing "o/r#14" "$(cut -d' ' -f1 "$CONF/store/tasks/alpha.parked" | paste -sd' ' -)"
t park-an-old-engine-says-upgrade 1 "$(grep -c 'crew upgrade alpha' <<<"$OUT")"
t park-an-old-engine-leaves-no-order no "$([ -e "$CONF/store/tasks/alpha.order" ] && echo yes || echo no)"
t park-an-old-engine-is-not-read-for-claims 0 "$(calls 'claims alpha')"
rm -f "$STATE/alpha.noengine"
# An exit 127 from a current engine is a failure like any other, never "old".
printf '127\n' >"$STATE/alpha.order-rc"
capture park alpha
t park-127-is-a-failure-not-an-old-engine 0 "$(grep -c 'crew upgrade alpha' <<<"$OUT")"
t park-127-keeps-the-order "park o/r#40" "$(cut -d' ' -f1,2 "$CONF/store/tasks/alpha.order")"
capture park alpha --abort
t park-abort-withdraws-it no "$([ -e "$CONF/store/tasks/alpha.order" ] && echo yes || echo no)"
t park-abort-leaves-it-unparked "o/r#14" "$(cut -d' ' -f1 "$CONF/store/tasks/alpha.parked" | paste -sd' ' -)"
rm -f "$STATE/alpha.order-rc"
# A held member's task is not ordered: lift the hold first.
printf 'stopped 2026-10-23T12:00:00Z op\n' >"$CONF/store/intent/alpha"
capture cancel alpha
t cancel-a-held-member-is-refused 1 "$RC"
t cancel-a-held-member-names-start 1 "$(grep -c "crew start alpha" <<<"$OUT")"
rm -f "$CONF/store/intent/alpha"
# finish: no new claims — staged, a ready issue is no wake, start lifts it.
capture finish alpha
t finish-exits-0 0 "$RC"
t finish-records-the-hold no-new-claims "$(cut -d' ' -f1 "$CONF/store/hold/alpha")"
t finish-stages-the-hold 1 "$(grep -cx 'hold no-new-claims' "$STATE/alpha.task-orders")"
t finish-keeps-the-member-on-duty no "$([ -e "$CONF/store/intent/alpha" ] && echo yes || echo no)"
ht_board 'I 41 2026-10-23T18:00:00Z ready -' '' ''
rm -f "$CONF/store/wake"/alpha.*; echo stopped >"$STATE/alpha.state"; printf '0\n' >"$STATE/alpha.idle"; : >"$STATE/calls"
capture tick
t tick-a-ready-issue-does-not-wake-a-finishing-member 0 "$(grep -c 'alpha: .*why=.*ready#o/r#41' <<<"$OUT")"
rm -f "$CONF/store/hold/alpha"
rm -f "$CONF/store/wake"/alpha.*; : >"$STATE/calls"
capture tick
t tick-without-the-hold-it-wakes-for-ready 1 "$(grep -c 'alpha: .*why=.*ready#o/r#41' <<<"$OUT")"
echo running >"$STATE/alpha.state"
capture finish alpha
capture start alpha
t start-lifts-no-new-claims no "$([ -e "$CONF/store/hold/alpha" ] && echo yes || echo no)"
t start-says-it-claims-again 1 "$(grep -c 'alpha: it claims new work again' <<<"$OUT")"
t start-restages-without-the-hold 0 "$(grep -c 'hold no-new-claims' "$STATE/alpha.task-orders")"
# --- review round 1 (#1013) -------------------------------------------------
rm -rf "$CONF/store/tasks" "$CONF/store/hold"; rm -f "$STATE/alpha.lock" "$STATE/alpha.order-rc" "$STATE/alpha.order-out"
echo running >"$STATE/alpha.state"; : >"$STATE/calls"
# The park names its pull requests; the host keeps them, so their wakes go.
printf 'o/r#50\n' >"$STATE/alpha.claims"; printf '  o/r#51: returned to draft\nparked o/r#50 pr=51\n' >"$STATE/alpha.order-out"
capture park alpha
t r1-park-records-its-prs "pr=51" "$(awk '$1 == "o/r#50" { print $4 }' "$CONF/store/tasks/alpha.parked")"
rm -f "$STATE/alpha.order-out"
ht_filter() { ( CONFIG_DIR="$CONF"; source "$ROOT/shared/lib/host/intent.sh"; source "$ROOT/shared/lib/host/tasks.sh"; task_wake_filter "$1" ); }
t r1-a-parked-prs-wakes-go "attention#o/r#50 -|pr#o/r#52 t|ready#o/r#53 t" \
  "$(printf 'pr#o/r#51 t\nwait#o/r#51 -\nreview#o/r#51 t\nattention#o/r#50 -\npr#o/r#52 t\nready#o/r#53 t\n' | ht_filter alpha | paste -sd'|' -)"
# ...and so do a review sleep's (#1061): a parked PR's merge or comment.
t r1-a-parked-prs-review-sleep-wakes-go "closed#o/r#52 -" \
  "$(printf 'closed#o/r#51 -\ncomment#o/r#51 -\nclosed#o/r#52 -\n' | ht_filter alpha | paste -sd'|' -)"
printf 'o/r#53 %s\n' "$(date +%s)" >"$CONF/store/tasks/alpha.cancelled"
t r1-a-cancelled-issue-wakes-nothing "" "$(printf 'ready#o/r#53 t\n' | ht_filter alpha)"
printf 'o/r#53 %s\n' "$(( $(date +%s) - 8 * 86400 ))" >"$CONF/store/tasks/alpha.cancelled"
t r1-an-old-cancel-wakes-again "ready#o/r#53 t" "$(printf 'ready#o/r#53 t\n' | ht_filter alpha)"
rm -f "$CONF/store/tasks/alpha.cancelled"
# A finished cancel is remembered on the host and staged.
printf 'o/r#50\no/r#60\n' >"$STATE/alpha.claims"; : >"$STATE/calls"
capture cancel alpha o/r#60
t r1-a-cancel-is-kept-on-the-host "o/r#60" "$(cut -d' ' -f1 "$CONF/store/tasks/alpha.cancelled")"
t r1-a-cancel-is-staged 1 "$(grep -c '^cancelled o/r#60 [0-9]' "$STATE/alpha.task-orders")"
# A claim gone from the member (closed, or handed on): the order goes, said.
printf 'o/r#50\no/r#61\n' >"$STATE/alpha.claims"; printf '3\n' >"$STATE/alpha.order-rc"
printf 'gone o/r#61: it is closed\n' >"$STATE/alpha.order-out"
capture park alpha
t r1-a-gone-claim-exits-0 0 "$RC"
t r1-a-gone-claim-withdraws-the-order no "$([ -e "$CONF/store/tasks/alpha.order" ] && echo yes || echo no)"
t r1-a-gone-claim-is-not-parked "o/r#50" "$(cut -d' ' -f1 "$CONF/store/tasks/alpha.parked" | paste -sd' ' -)"
t r1-a-gone-claim-is-said 1 "$(grep -c 'alpha: the park of o/r#61 is withdrawn — it is closed' <<<"$OUT")"
rm -f "$STATE/alpha.order-out"
# A failing order: counted, and at the third the operator's — the member
# works on (its crontab live again, its wakes read) while the tick retries.
printf '1\n' >"$STATE/alpha.order-rc"; : >"$STATE/calls"
capture park alpha
t r1-a-failure-is-counted 1 "$(cat "$CONF/store/tasks/alpha.fails")"
capture tick
capture tick
t r1-the-third-failure-is-the-operators 1 "$(grep -c 'alpha: the park of o/r#61 failed 3 times (it did not finish) — it is in Needs you; the member works on meanwhile' <<<"$OUT")"
t r1-the-member-works-on 1 "$(calls 'cron-resume alpha')"
t r1-its-status-says-so 1 "$(run_crew status 2>&1 | grep -c 'parking o/r#61 since .* — 3 failed attempt(s); crew park alpha --abort withdraws it')"
: >"$STATE/calls"
capture tick
t r1-a-stuck-order-no-longer-holds-the-tick 1 "$(grep -c 'alpha: idle\|alpha: woke\|alpha: stopping after' <<<"$OUT")"
capture cancel alpha --abort
t r1-abort-names-the-order-under-way 1 "$(grep -c "the order under way is a park of o/r#61 — 'crew park alpha --abort' withdraws it" <<<"$OUT")"
capture park alpha --abort
t r1-abort-withdraws-the-park no "$([ -e "$CONF/store/tasks/alpha.order" ] && echo yes || echo no)"
t r1-abort-clears-the-count no "$([ -e "$CONF/store/tasks/alpha.fails" ] && echo yes || echo no)"
rm -f "$STATE/alpha.order-rc"
# An order on a sleeping box: the tick starts it for the order, through its
# own admission, finishes it, and starts no session.
echo stopped >"$STATE/alpha.state"; : >"$STATE/calls"
printf 'cancel o/r#50 2026-10-23T12:00:00Z op 0\n' >"$CONF/store/tasks/alpha.order"
capture tick
t r1-an-order-start-is-held-by-the-cap-as-any 1 "$(grep -c 'alpha: held — 2 of 2 boxes running; why=order#o/r#50' <<<"$OUT")"
t r1-and-says-it-is-pending 1 "$(grep -c 'alpha: the cancel of o/r#50 waits for its box (stopped) — the tick starts it for the order' <<<"$OUT")"
echo stopped >"$STATE/beta.state"; : >"$STATE/calls"
capture tick
echo running >"$STATE/beta.state"
t r1-a-sleeping-box-is-started-for-its-order 1 "$(grep -c 'alpha: starting why=order#o/r#50' <<<"$OUT")"
t r1-the-order-is-finished-at-once 1 "$(calls 'order alpha cancel o/r 50')"
t r1-no-session-is-started-for-it 0 "$(calls 'wake alpha')"
# member_bring_up keeps a pending order's crontab paused.
printf 'park o/r#50 2026-10-23T12:00:00Z op 0\n' >"$CONF/store/tasks/alpha.order"
echo stopped >"$STATE/alpha.state"; : >"$STATE/calls"
capture start alpha
t r1-a-start-keeps-an-orders-crontab-paused "cron-pause alpha" "$(grep -E '^cron-(pause|resume) alpha' "$STATE/calls" | paste -sd'|' -)"
rm -f "$CONF/store/tasks/alpha.order"
# Unparks the box dispatched leave the host's record.
echo running >"$STATE/alpha.state"
printf 'o/r#70 2026-10-23T12:00:00Z op\no/r#71 2026-10-23T12:00:00Z op\n' >"$CONF/store/tasks/alpha.next"
printf 'o/r#70 2026-10-23T12:00:00Z\no/r#71 2026-10-01T00:00:00Z\n' >"$STATE/alpha.unparked-done"
capture tick
t r1-a-dispatched-unpark-leaves-next "o/r#71" "$(cut -d' ' -f1 "$CONF/store/tasks/alpha.next")"
# A parked claim no longer the member's leaves the parked list, said.
printf 'o/r#50\n' >"$STATE/alpha.claims"
printf 'o/r#50 2026-10-23T12:00:00Z op\no/r#80 2026-10-23T12:00:00Z op\n' >"$CONF/store/tasks/alpha.parked"
rm -f "$CONF/store/tasks/alpha.checked"
capture tick
t r1-a-gone-parked-claim-is-dropped "o/r#50" "$(cut -d' ' -f1 "$CONF/store/tasks/alpha.parked")"
t r1-and-said 1 "$(grep -c 'alpha: o/r#80 is no longer its claim (closed, or handed on) — dropped from its parked list' <<<"$OUT")"
capture unpark alpha o/r#80
t r1-unparking-a-dropped-claim-is-refused 1 "$RC"
# Staging that fails while the host holds orders holds the member.
: >"$CONF/store/tasks/alpha.unstaged"; mkdir -p "$CONF/store/hold"; printf 'no-new-claims x op\n' >"$CONF/store/hold/alpha"
capture tick
t r1-a-restaging-clears-the-flag no "$([ -e "$CONF/store/tasks/alpha.unstaged" ] && echo yes || echo no)"
t r1-and-is-said 1 "$(grep -c 'alpha: its task orders are staged again' <<<"$OUT")"
capture status
t r1-status-shows-the-hold-and-parked 1 "$(grep -c 'alpha .*no new claims since .* · parked: o/r#50' <<<"$OUT")"
# --- review round 2 (#1013) -------------------------------------------------
rm -rf "$CONF/store/tasks" "$CONF/store/hold"; rm -f "$STATE/alpha.lock" "$STATE/alpha.order-rc" "$STATE/alpha.order-out"
mkdir -p "$CONF/store/tasks"
echo running >"$STATE/alpha.state"; printf 'o/r#50\n' >"$STATE/alpha.claims"
# P1: an order failed TASK_ORDER_MAX_FAILS times never ends a run: past its
# deadline, a busy member is left to finish, and the order waits for idle.
printf 'park o/r#50 2026-10-23T12:00:00Z op 1\n' >"$CONF/store/tasks/alpha.order"; echo 3 >"$CONF/store/tasks/alpha.fails"
printf 'held 40\n' >"$STATE/alpha.lock"; : >"$STATE/calls"
capture tick
t r2-a-stuck-order-never-hard-stops 0 "$(calls 'stoprun alpha')"
t r2-it-waits-for-idle 1 "$(grep -c 'alpha: the park of o/r#50 (in Needs you) is tried again once the member is idle (busy) — no hard stop' <<<"$OUT")"
t r2-nor-pauses-the-crontab 0 "$(calls 'cron-pause alpha')"
: >"$STATE/alpha.lock"; printf '1\n' >"$STATE/alpha.order-rc"; : >"$STATE/calls"
capture tick
t r2-idle-it-is-tried "1|0" "$(calls 'order alpha park o/r 50')|$(calls 'cron-pause alpha')"
# ...and a start leaves its crontab live (only an order that holds pauses it).
echo stopped >"$STATE/alpha.state"; : >"$STATE/calls"
capture start alpha
t r2-a-start-arms-a-stuck-orders-member "stage alpha|cron-resume alpha" "$(grep -E '^(cron-(pause|resume)|stage) alpha' "$STATE/calls" | head -2 | paste -sd'|' -)"
rm -f "$STATE/alpha.order-rc" "$CONF/store/tasks/alpha.order" "$CONF/store/tasks/alpha.fails"
# P2: started for an order AND other work: the order is finished first, and the
# session only once it is; an order that did not finish starts no session.
echo stopped >"$STATE/alpha.state"; echo stopped >"$STATE/beta.state"
printf 'cancel o/r#50 2026-10-23T12:00:00Z op 0\n' >"$CONF/store/tasks/alpha.order"
printf '1\n' >"$STATE/alpha.order-rc"; : >"$STATE/calls"
ht_board 'I 23 2026-10-23T23:00:00Z ready -' '' ''
capture tick
t r2-started-for-an-order-and-work 1 "$(grep -c 'alpha: starting why=.*order#o/r#50' <<<"$OUT")"
t r2-the-order-is-tried-first 1 "$(calls 'order alpha cancel o/r 50')"
t r2-unfinished-it-starts-no-session "0|1" "$(calls 'wake alpha')|$(grep -c 'alpha: the cancel of o/r#50 is not finished — no session beside it' <<<"$OUT")"
rm -f "$STATE/alpha.order-rc"
echo stopped >"$STATE/alpha.state"; : >"$STATE/calls"
ht_board 'I 24 2026-10-23T23:30:00Z ready -' '' ''
capture tick
t r2-finished-the-session-follows "order alpha cancel o/r 50|wake alpha" "$(grep -E '^(order alpha|wake alpha)' "$STATE/calls" | cut -d' ' -f1-5 | sed 's/^wake alpha.*/wake alpha/' | paste -sd'|' -)"
echo running >"$STATE/beta.state"
# M2: a cancel names its PR; for TASK_CANCEL_AVOID_DAYS its wakes go too.
echo running >"$STATE/alpha.state"; printf 'o/r#60\n' >"$STATE/alpha.claims"
printf 'cancelled o/r#60 — back to ready pr=61\n' >"$STATE/alpha.order-out"; : >"$STATE/calls"
capture cancel alpha o/r#60
t r2-a-cancel-keeps-its-prs "pr=61" "$(awk '$1 == "o/r#60" { print $3 }' "$CONF/store/tasks/alpha.cancelled")"
t r2-a-cancelled-prs-wakes-go "ready#o/r#62 t" "$(printf 'pr#o/r#61 t\nwait#o/r#61 -\nreview#o/r#61 t\nready#o/r#62 t\n' | ht_filter alpha | paste -sd'|' -)"
t r2-the-host-stages-its-avoid-days 1 "$(grep -cx 'avoid-days 7' "$STATE/alpha.task-orders")"
rm -f "$STATE/alpha.order-out"
# M3: a start stages the orders BEFORE its crontab is live; one whose orders
# cannot be staged keeps it paused, flagged.
echo stopped >"$STATE/alpha.state"; : >"$STATE/calls"
capture start alpha
t r2-a-start-stages-before-cron "stage alpha|cron-resume alpha" "$(grep -E '^(cron-(pause|resume)|stage) alpha' "$STATE/calls" | head -2 | paste -sd'|' -)"
echo stopped >"$STATE/alpha.state"; : >"$STATE/alpha.putfail"; : >"$STATE/calls"
capture start alpha
t r2-unstaged-a-start-stays-paused "0|1" "$(calls 'cron-resume alpha')|$(calls 'cron-pause alpha')"
t r2-and-flagged 0 "$(cat "$CONF/store/tasks/alpha.unstaged")"
# L4: held that way for TASK_ORDER_MAX_FAILS ticks, the idle member is stopped
# and in Needs you; stopped, it is not started for work until they stage.
: >"$STATE/calls"
capture tick
capture tick
t r2-held-ticks-are-counted 2 "$(cat "$CONF/store/tasks/alpha.unstaged")"
t r2-not-stopped-before-the-cap 0 "$(calls 'down alpha')"
capture tick
t r2-at-the-cap-it-is-stopped 1 "$(calls 'down alpha')"
t r2-and-said 1 "$(grep -c "alpha: its task orders could NOT be staged (3 ticks) — stopped, and in Needs you; 'crew start alpha' tries again" <<<"$OUT")"
# The gate alone holds it: room is made (beta stopped), and new work is there.
echo stopped >"$STATE/beta.state"; : >"$STATE/calls"
ht_board 'I 25 2026-10-24T00:00:00Z ready -' '' ''
capture tick
echo running >"$STATE/beta.state"
t r2-stopped-unstaged-is-not-started 0 "$(calls 'start alpha')"
t r2-the-gate-says-why 1 "$(grep -c "alpha: not started for work — its task orders could not be staged (Needs you); 'crew start alpha' tries again" <<<"$OUT")"
rm -f "$STATE/alpha.putfail"
capture start alpha
t r2-a-start-that-stages-clears-it no "$([ -e "$CONF/store/tasks/alpha.unstaged" ] && echo yes || echo no)"
# --- review round 3 (#1013) -------------------------------------------------
# THE ONE CRONTAB RESUME: the raw resume has one caller, task_cron_arm, which
# stages the orders first and keeps an order's or a failed staging's pause.
t r3-the-raw-resume-has-one-caller "task_cron_arm" "$(awk '
    /^[A-Za-z_][A-Za-z0-9_]*\(\) \{/ { fn = $1; sub(/\(\)/, "", fn) }
    /_host_resume_raw_sh/ && !/^[[:space:]]*#/ { print fn }' "${CREW_CLI_SOURCES[@]}" | paste -sd' ' -)"
t r3-no-host-lib-resumes-raw "" "$(grep -n '_host_resume_raw_sh' "$ROOT"/shared/lib/host/*.sh | grep -v '^[^:]*pause.sh:' | grep -v ':[[:space:]]*#' || true)"
t r3-the-old-name-is-gone "" "$(grep -rn '[^_]host_resume_sh' "$ROOT/cli" "$ROOT"/shared/lib/host/ || true)"
rm -rf "$CONF/store/tasks" "$CONF/store/hold"; rm -f "$STATE/alpha.lock" "$STATE/alpha.order-rc" "$STATE/alpha.order-out" "$STATE/alpha.putfail"
mkdir -p "$CONF/store/tasks"
echo running >"$STATE/alpha.state"; printf 'o/r#50\n' >"$STATE/alpha.claims"
# PB: `crew resume` of a member whose park is under way keeps it paused, said.
printf 'park o/r#50 2026-10-23T12:00:00Z op 0\n' >"$CONF/store/tasks/alpha.order"; : >"$STATE/calls"
capture resume alpha
t r3-resume-under-an-order-stays-paused "0|1" "$(calls 'cron-resume alpha')|$(calls 'cron-pause alpha')"
t r3-and-says-why 1 "$(grep -c "alpha: its crontab stays paused — the park of o/r#50 is under way; the host tick finishes it" <<<"$OUT")"
# PA: a hard stop that fails is a failed attempt, counted to Needs you.
printf 'park o/r#50 2026-10-23T12:00:00Z op 1\n' >"$CONF/store/tasks/alpha.order"
printf 'held 40\n' >"$STATE/alpha.lock"; echo 1 >"$STATE/alpha.stoprun-rc"; : >"$STATE/calls"
capture tick
t r3-a-failed-hard-stop-is-counted 1 "$(cat "$CONF/store/tasks/alpha.fails")"
t r3-and-said 1 "$(grep -c 'alpha: the park of o/r#50: the hard stop FAILED: the run holding the lock did not end (1 of 3)' <<<"$OUT")"
capture tick
capture tick
t r3-the-third-is-in-needs-you 1 "$(grep -c 'alpha: the park of o/r#50 failed 3 times (the hard stop FAILED' <<<"$OUT")"
t r3-its-crontab-is-live-again 1 "$(calls 'cron-resume alpha')"
: >"$STATE/calls"
capture tick
t r3-past-the-cap-no-more-hard-stops 0 "$(calls 'stoprun alpha')"
rm -f "$STATE/alpha.stoprun-rc" "$CONF/store/tasks/alpha.order" "$CONF/store/tasks/alpha.fails"; : >"$STATE/alpha.lock"
# M4: the unpark's board half is owed until it lands — recorded, retried by the
# tick, counted to Needs you; landed, the record goes.
printf 'o/r#50 2026-10-23T12:00:00Z op\n' >"$CONF/store/tasks/alpha.parked"; printf '1\n' >"$STATE/alpha.order-rc"; : >"$STATE/calls"
capture unpark alpha o/r#50
t r3-an-unlanded-unpark-is-owed 1 "$(awk '$1 == "o/r#50" { print $4 }' "$CONF/store/tasks/alpha.unboard")"
t r3-its-time-goes-with-it 1 "$(grep -cE 'order alpha unpark o/r 50 [^ ]+ alpha [0-9]{4}-' "$STATE/calls")"
t r3-the-unpark-stands 1 "$(grep -c '^o/r#50 ' "$CONF/store/tasks/alpha.next")"
capture tick
capture tick
t r3-the-tick-retries-it 3 "$(awk '$1 == "o/r#50" { print $4 }' "$CONF/store/tasks/alpha.unboard")"
# shellcheck disable=SC2016  # the backticks are the message's own
t r3-at-the-cap-it-is-in-needs-you 1 "$(grep -c 'alpha: the board half of the unpark of o/r#50 (its comment, then `set-aside` off) failed 3 times — it is in Needs you' <<<"$OUT")"
t r3-the-same-unpark-same-time "1" "$(grep 'order alpha unpark o/r 50' "$STATE/calls" | awk '{print $NF}' | sort -u | wc -l | tr -d ' ')"
rm -f "$STATE/alpha.order-rc"
capture tick
t r3-landed-the-record-goes no "$([ -e "$CONF/store/tasks/alpha.unboard" ] && echo yes || echo no)"
# L6: a stale .unstaged with no orders at all is cleared, not held.
rm -rf "$CONF/store/tasks"; mkdir -p "$CONF/store/tasks"; echo 2 >"$CONF/store/tasks/alpha.unstaged"
: >"$STATE/alpha.putfail"; : >"$STATE/calls"
capture tick
rm -f "$STATE/alpha.putfail"
t r3-a-stale-unstaged-is-cleared no "$([ -e "$CONF/store/tasks/alpha.unstaged" ] && echo yes || echo no)"
t r3-and-holds-nothing 0 "$(calls 'cron-pause alpha')"
# L7: `export KEY=` in fleet.conf is read, as the floor reads it.
cp "$CONF/fleet.conf" "$STATE/fleet.conf.r3" 2>/dev/null || : >"$STATE/fleet.conf.r3"
printf '\nexport TASK_ORDER_MAX_FAILS="5"\n' >>"$CONF/fleet.conf"
# shellcheck disable=SC2034  # read by the evaluated tick_conf_value
t r3-export-settings-are-read 5 "$( (CONFIG_DIR="$CONF"; CREW_ROOT="$ROOT"; eval "$(sed -n '/^tick_conf_value() {/,/^}/p' "${CREW_CLI_SOURCES[@]}")"; tick_conf_value TASK_ORDER_MAX_FAILS) )"
cp "$STATE/fleet.conf.r3" "$CONF/fleet.conf"
# --- review round 4 (#1013) -------------------------------------------------
# L2: the guards, each a function of a tree, so an evasion can be shown to
# red it. What runs a member: the CLI, the host libraries, the box's scripts,
# the installer and the floor's server (the drill arms and disarms its own
# rehearsal boxes by hand, and is not a path a member's crontab takes).
r4_shipped() { printf '%s\n' "$1/cli" "$1/shared/lib" "$1/shared/bin" "$1/shared/install.sh" "$1/fleet-floor/server"; }
# The raw resume outside the CLI (whose one caller the r3 test pins): its
# definition alone, in pause.sh.
r4_raw_resume_mentions() { # ROOT
  # shellcheck disable=SC2046  # the list is paths without spaces
  grep -rn '_host_resume_raw_sh' $(r4_shipped "$1") 2>/dev/null | grep -v "^$1/cli/" \
    | grep -vE '^[^:]+:[0-9]+:[[:space:]]*#' | sed -E "s|^$1/||; s|:[0-9]+:|:|"
}
# Every crontab written from what ships, by file: the install's arm, and
# pause.sh's pause and resume. Any other — a raw
# un-comment of the paused line, piped into `crontab -` — reds.
# The guard itself, in Python (#1013 r6): a line is read as code once the
# arguments of a message verb (echo, printf, die, warn, usage_error, say) are
# taken out — a single-quoted one whole, a double-quoted one down to its
# $(…) and `…` — and `crontab <arg>` in command position (after a separator,
# a quote, `$(`, a backtick, `!`, or a word such as if/then/else/do/exec/
# command/sudo), `-u <user>` allowed, with an arg that is not an option
# (`-` itself, stdin, is a write) is a write. Python docstrings are prose.
cat >"$TMP/r4-crontab-writes.py" <<'PY'
import os, re, sys
root = sys.argv[1]
paths = sys.argv[2:]
MSG = re.compile(r'''\b(echo|printf|die|warn|usage_error|say)\b((?:[ \t]+(?:-\w+|"(?:[^"\\]|\\.)*"|'[^']*'|[^\s;|&"'()]+))*)''')
DQ = re.compile(r'"(?:[^"\\]|\\.)*"')
SQ = re.compile(r"'[^']*'")
SUB = re.compile(r'\$\((?:[^()]|\([^()]*\))*\)|`[^`]*`')
def prose_out(args):
    args = SQ.sub(" ", args)
    return DQ.sub(lambda m: " " + " ".join(SUB.findall(m.group(0))) + " ", args)
WRITE = re.compile(r'''(?:^|[;|&({`!'"]|\$\(|\b(?:then|do|if|elif|else|exec|command|sudo|time|while|until)\b)\s*crontab\s+(?:-u\s+\S+\s+)?(?:-(?![A-Za-z])|[^-\s])''')
counts = {}
for top in paths:
    files = [top] if os.path.isfile(top) else [os.path.join(d, f) for d, _, fs in os.walk(top) for f in fs]
    for path in files:
        if "__pycache__" in path or path.endswith((".pyc", ".pyo")):
            continue
        try:
            lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
        except OSError:
            continue
        doc = False
        for line in lines:
            # A Python docstring is prose: its lines are skipped whole.
            if path.endswith(".py") and line.count('"""') % 2 == 1:
                doc = not doc
                continue
            if doc or "crontab" not in line or line.lstrip().startswith("#"):
                continue
            code = MSG.sub(lambda m: m.group(1) + prose_out(m.group(2)), line)
            if WRITE.search(code):
                rel = os.path.relpath(path, root)
                counts[rel] = counts.get(rel, 0) + 1
print("".join("%s:%d " % (k, counts[k]) for k in sorted(counts)), end="")
PY
r4_crontab_writes() { # ROOT
  # shellcheck disable=SC2046  # the list is paths without spaces
  python3 "$TMP/r4-crontab-writes.py" "$1" $(r4_shipped "$1")
}
# --arm-cron outside the installer: hire_box's install (which arms through
# task_cron_arm after it) and the upgrade's (which keeps the armed state it read).
r4_arm_cron_sites() { # ROOT
  # shellcheck disable=SC2046
  grep -rn -- '--arm-cron' $(r4_shipped "$1") 2>/dev/null | grep -v "^$1/shared/install.sh:" \
    | grep -vE '^[^:]+:[0-9]+:[[:space:]]*#' | sed -E "s|^$1/||; s|:.*||" | sort | uniq -c | awk '{ printf "%s:%s ", $2, $1 }'
}
t r4-the-raw-resume-is-only-defined "shared/lib/host/pause.sh:_host_resume_raw_sh() {" "$(r4_raw_resume_mentions "$ROOT")"
t r4-no-other-crontab-write "shared/install.sh:1 shared/lib/host/pause.sh:2 " "$(r4_crontab_writes "$ROOT")"
t r4-no-other-arm-cron "cli/lib/hire.sh:1 cli/lib/upgrade.sh:1 " "$(r4_arm_cron_sites "$ROOT")"
t r4-a-hire-arms-through-the-one-resume 1 "$(sed -n '/^hire_box() {/,/^}/p' "${CREW_CLI_SOURCES[@]}" | awk '/--arm-cron/ && !a { a = NR } /task_cron_arm/ && a { r = 1 } END { print r + 0 }')"
# The evasions the review named, each in a copy of the tree, red their guard.
r4ev="$TMP/r4ev"; mkdir -p "$r4ev/shared/lib/host" "$r4ev/cli/lib"
cp "$ROOT/shared/lib/host/pause.sh" "$r4ev/shared/lib/host/"; : >"$r4ev/cli/crew"; : >"$r4ev/cli/lib/task-verbs.sh"
printf 'host_resume_again() { _host_resume_raw_sh; }\n' >>"$r4ev/shared/lib/host/pause.sh"
t r4-a-second-raw-resume-in-pause-sh-reds 0 "$([ "$(r4_raw_resume_mentions "$r4ev")" = "shared/lib/host/pause.sh:_host_resume_raw_sh() {" ] && echo 1 || echo 0)"
cp "$ROOT/shared/lib/host/pause.sh" "$r4ev/shared/lib/host/"
# Each evasion is planted in the entry point and again in a module (#1058):
# the guards read cli/ whole, and both halves of it are shown to red.
for r4_at in cli/crew cli/lib/task-verbs.sh; do
# shellcheck disable=SC2016  # the evasion's own text
printf '%s\n' 'bxn "$b" '"'"'crontab -l | sed "s|^#CREW-FLOOR-PAUSED ||" | crontab -'"'" >"$r4ev/$r4_at"
t "r4-a-raw-uncomment-reds[$r4_at]" 0 "$([ "$(r4_crontab_writes "$r4ev")" = "shared/lib/host/pause.sh:2 " ] && echo 1 || echo 0)"
printf 'x=1; crontab saved-cron.txt\n' >"$r4ev/$r4_at"
t "r5-a-crontab-from-a-relative-path-reds[$r4_at]" 0 "$([ "$(r4_crontab_writes "$r4ev")" = "shared/lib/host/pause.sh:2 " ] && echo 1 || echo 0)"
# Round 6: every other shape of a write reds it, one at a time; prose in a
# message does not.
r6_n=0
while IFS= read -r r6_ev; do
  r6_n=$((r6_n + 1)); printf '%s\n' "$r6_ev" >"$r4ev/$r4_at"
  t "r6-a-write-reds-${r6_n}[$r4_at]" "$r4_at:1 shared/lib/host/pause.sh:2 " "$(r4_crontab_writes "$r4ev")"
done <<'EVASIONS'
if crontab f; then :; fi
! crontab f
x=`crontab f`
exec crontab f
command crontab f
else crontab f
sudo crontab f
crontab -u user f
crontab -u user -
echo "$(crontab f)"
EVASIONS
r6_n=0
while IFS= read -r r6_ev; do
  r6_n=$((r6_n + 1)); printf '%s\n' "$r6_ev" >"$r4ev/$r4_at"
  t "r6-prose-is-not-a-write-${r6_n}[$r4_at]" "shared/lib/host/pause.sh:2 " "$(r4_crontab_writes "$r4ev")"
done <<'PROSE'
die "crontab paused, no wake"
warn "crontab is off"
echo 'crontab stays'
echo "  $b: held (crontab paused, no wake) $(task_order_max_fails)"
crontab -u user -l
PROSE
# shellcheck disable=SC2016  # the evasion's own text
printf 'install_staged_engine "$b" "--arm-cron"\n' >"$r4ev/$r4_at"
t "r4-a-new-arm-cron-reds[$r4_at]" "$r4_at:1 " "$(r4_arm_cron_sites "$r4ev")"
: >"$r4ev/$r4_at"
done
rm -rf "$r4ev"
rm -rf "$CONF/store/tasks" "$CONF/store/hold"; mkdir -p "$CONF/store/tasks"
rm -f "$STATE/alpha.lock" "$STATE/alpha.order-rc" "$STATE/alpha.order-out" "$STATE/alpha.putfail" "$STATE/alpha.stoprun-rc"
echo running >"$STATE/alpha.state"; printf 'o/r#50\n' >"$STATE/alpha.claims"
# M-B (probe P1): a park of a claim whose unpark's board half is still owed
# drops that half — run later, it would strip the `set-aside` the park put on.
printf 'o/r#50 2026-10-23T12:00:00Z op\n' >"$CONF/store/tasks/alpha.parked"; echo 1 >"$STATE/alpha.order-rc"
capture unpark alpha o/r#50
t r4-p1-the-unpark-is-owed 1 "$(grep -c '^o/r#50 ' "$CONF/store/tasks/alpha.unboard" 2>/dev/null)"
rm -f "$STATE/alpha.order-rc"; : >"$STATE/calls"
capture park alpha o/r#50
t r4-p1-the-park-is-done 1 "$(grep -c 'alpha: o/r#50: done park' <<<"$OUT")"
t r4-p1-the-owed-unpark-is-dropped no "$([ -s "$CONF/store/tasks/alpha.unboard" ] && echo yes || echo no)"
capture tick
t r4-p1-the-tick-unparks-nothing 0 "$(grep -c '^order alpha unpark' "$STATE/calls")"
t r4-p1-it-stays-parked 1 "$(grep -c '^o/r#50 ' "$CONF/store/tasks/alpha.parked")"
# ...and a cancel the same.
rm -rf "$CONF/store/tasks"; mkdir -p "$CONF/store/tasks"
printf 'o/r#50 2026-10-23T12:00:00Z op\n' >"$CONF/store/tasks/alpha.parked"; echo 1 >"$STATE/alpha.order-rc"
capture unpark alpha o/r#50
rm -f "$STATE/alpha.order-rc"; : >"$STATE/calls"
capture cancel alpha o/r#50
t r4-a-cancel-drops-the-owed-unpark-too no "$([ -s "$CONF/store/tasks/alpha.unboard" ] && echo yes || echo no)"
# L1: an unreadable lock probe is a failed attempt, counted; a step that goes
# as it should (the box answers, the order waits) starts the count again.
rm -rf "$CONF/store/tasks"; mkdir -p "$CONF/store/tasks"
printf 'park o/r#50 2026-10-23T12:00:00Z op 0\n' >"$CONF/store/tasks/alpha.order"
: >"$STATE/alpha.probe-mute"
capture tick
t r4-an-unreadable-probe-is-counted 1 "$(cat "$CONF/store/tasks/alpha.fails" 2>/dev/null)"
t r4-and-said 1 "$(grep -c 'alpha: the park of o/r#50: its box could not say whether a run holds its lock (1 of 3)' <<<"$OUT")"
capture tick
t r4-twice-in-a-row-is-two 2 "$(cat "$CONF/store/tasks/alpha.fails" 2>/dev/null)"
rm -f "$STATE/alpha.probe-mute"; printf 'held 40\n' >"$STATE/alpha.lock"
capture tick
# ...and an order that merely waits hides none of them (#1013 r5): the count
# goes only with the order — a wait between 199s would reset it forever.
t r5-a-wait-keeps-the-count 2 "$(cat "$CONF/store/tasks/alpha.fails" 2>/dev/null)"
rm -f "$CONF/store/tasks/alpha.order"; : >"$STATE/alpha.lock"
# M-A (c): finish on a box that is down marks its orders unstaged — any start
# stages the hold before its crontab is live.
rm -rf "$CONF/store/tasks" "$CONF/store/hold"; mkdir -p "$CONF/store/tasks"
echo stopped >"$STATE/alpha.state"; : >"$STATE/calls"
capture finish alpha
t r4-finish-on-a-stopped-box-is-unstaged yes "$([ -e "$CONF/store/tasks/alpha.unstaged" ] && echo yes || echo no)"
# `crew up` starts it (a `crew start` would lift the hold): staged on the way.
rm -f "$STATE/alpha.task-orders"
capture up
t r4-up-starts-it-and-stages-the-hold "1 yes no" "$(calls 'start alpha') $([ "$(calls 'stage alpha')" -ge 1 ] && echo yes || echo no) $([ -e "$CONF/store/tasks/alpha.unstaged" ] && echo yes || echo no)"
t r4-the-hold-is-in-the-box 1 "$(grep -c '^hold no-new-claims' "$STATE/alpha.task-orders" 2>/dev/null)"
t r4-staged-before-its-crontab-is-live yes "$(awk '/^start alpha/ { a = NR } /^stage alpha/ && a && !s { s = NR } /^cron-resume alpha/ && s && !r { r = NR } END { print (a && s && r && s < r) ? "yes" : "a=" a " s=" s " r=" r }' "$STATE/calls")"
rm -rf "$CONF/store/hold"
# M-C: on a fleet whose repository is not settled, park, cancel and unpark
# start no box — the gate holds every start; an unpark is recorded on the host.
rm -rf "$CONF/store/tasks"; mkdir -p "$CONF/store/tasks"
printf 'x/one\ny/two\n' >"$CONF/repos.txt"
echo stopped >"$STATE/alpha.state"; : >"$STATE/calls"
capture park alpha o/r#50
t r4-unsettled-park-starts-nothing "1 0" "$([ "$RC" -ne 0 ] && echo 1 || echo 0) $(calls 'start alpha')"
t r4-unsettled-park-says-why 1 "$(grep -c "alpha: asleep, and not started while this fleet's repository is not settled" <<<"$OUT")"
t r4-unsettled-park-records-nothing no "$([ -e "$CONF/store/tasks/alpha.order" ] && echo yes || echo no)"
capture cancel alpha o/r#50
t r4-unsettled-cancel-starts-nothing 0 "$(calls 'start alpha')"
printf 'o/r#50 2026-10-23T12:00:00Z op\n' >"$CONF/store/tasks/alpha.parked"
capture unpark alpha o/r#50
t r4-unsettled-unpark-starts-nothing "0 0" "$RC $(calls 'start alpha')"
t r4-unsettled-unpark-is-recorded "1 1" "$(grep -c '^o/r#50 ' "$CONF/store/tasks/alpha.next") $(grep -c '^o/r#50 ' "$CONF/store/tasks/alpha.unboard")"
t r4-unsettled-unpark-says-it-waits 1 "$(grep -c "alpha: unparked o/r#50 — its next work, recorded on the host; not started while this fleet's repository is not settled" <<<"$OUT")"
# A running member is not woken for it either: the board half waits too.
echo running >"$STATE/alpha.state"; rm -rf "$CONF/store/tasks"; mkdir -p "$CONF/store/tasks"; : >"$STATE/calls"
printf 'o/r#50 2026-10-23T12:00:00Z op\n' >"$CONF/store/tasks/alpha.parked"
capture unpark alpha o/r#50
t r4-unsettled-running-not-woken "0 0" "$(grep -c '^wake alpha' "$STATE/calls") $(grep -c '^order alpha unpark' "$STATE/calls")"
rm -f "$CONF/repos.txt"; rm -rf "$CONF/store/tasks"
# --- review round 5 (#1013) -------------------------------------------------
# N2 (probe-mask): a hard stop that works, then a run taking the lock first,
# every tick — the count is not reset by the stop, so the order reaches the
# cap and Needs you rather than ending a run every five minutes unseen.
rm -rf "$CONF/store/tasks"; mkdir -p "$CONF/store/tasks"; rm -f "$CONF/repos.txt"
echo running >"$STATE/alpha.state"; printf 'o/r#50\n' >"$STATE/alpha.claims"
printf 'park o/r#50 2026-10-23T12:00:00Z op 1\n' >"$CONF/store/tasks/alpha.order"
echo 199 >"$STATE/alpha.order-rc"; : >"$STATE/calls"
r5_outs=""
for _ in 1 2 3 4 5; do
  printf 'held 40\n' >"$STATE/alpha.lock"
  capture tick
  r5_outs="$r5_outs$OUT"$'\n'
done
t r5-mask-reaches-the-cap 1 "$(grep -c 'alpha: the park of o/r#50 failed 3 times (a run took its lock first) — it is in Needs you' <<<"$r5_outs")"
t r5-mask-no-hard-stop-past-the-cap 3 "$(calls 'stoprun alpha')"
t r5-mask-tried-only-when-idle-past-the-cap 3 "$(cat "$CONF/store/tasks/alpha.fails" 2>/dev/null)"
rm -f "$STATE/alpha.order-rc"; : >"$STATE/alpha.lock"; rm -rf "$CONF/store/tasks"; mkdir -p "$CONF/store/tasks"
# Two refs sharing a prefix: parking o/r#5 drops o/r#5's owed unpark only.
printf 'o/r#5\no/r#50\n' >"$STATE/alpha.claims"
printf 'o/r#5 2026-10-23T12:00:00Z op 0\no/r#50 2026-10-23T12:00:00Z op 0\n' >"$CONF/store/tasks/alpha.unboard"
capture park alpha o/r#5
t r5-prefix-the-other-unpark-stays "0 1" "$(grep -c '^o/r#5 ' "$CONF/store/tasks/alpha.unboard") $(grep -c '^o/r#50 ' "$CONF/store/tasks/alpha.unboard")"
rm -rf "$CONF/store/tasks"; mkdir -p "$CONF/store/tasks"
# N1: an unpark recorded while the fleet's gate held every start is taken up
# once the fleet is settled — the tick starts the member for it, the board
# half lands, and the session is woken for the claim.
printf 'o/r#50\n' >"$STATE/alpha.claims"
printf 'x/one\ny/two\n' >"$CONF/repos.txt"
echo stopped >"$STATE/alpha.state"; echo stopped >"$STATE/beta.state"
printf 'o/r#50 2026-10-23T12:00:00Z op\n' >"$CONF/store/tasks/alpha.parked"
capture unpark alpha o/r#50
ht_board '' '' ''
: >"$STATE/calls"
capture tick
t r5-gated-tick-starts-nothing "1 0" "$([ "$RC" -ne 0 ] && echo 1 || echo 0) $(calls 'start alpha')"
rm -f "$CONF/repos.txt"; : >"$STATE/calls"
capture tick
t r5-settled-the-tick-starts-it-for-the-unpark 1 "$(calls 'start alpha')"
t r5-the-board-half-lands 1 "$(grep -c '^order alpha unpark o/r 50 ' "$STATE/calls")"
t r5-the-record-goes no "$([ -e "$CONF/store/tasks/alpha.unboard" ] && echo yes || echo no)"
t r5-woken-for-the-claim 1 "$(grep -c '^wake alpha .*unpark#o/r#50' "$STATE/calls")"
t r5-staged-as-its-next 1 "$(grep -c '^next o/r#50' "$STATE/alpha.task-orders" 2>/dev/null)"
echo running >"$STATE/beta.state"
# --- review round 6 (#1013) -------------------------------------------------
# M1: an order that ends — finished by the tick, or withdrawn — on a member
# that owes a re-stage (#1014) leaves its crontab paused: live, its cron would
# run on the old repository's staging.
rm -rf "$CONF/store/tasks"; mkdir -p "$CONF/store/tasks" "$CONF/store/restage-owed"
echo running >"$STATE/alpha.state"; printf 'o/r#50\n' >"$STATE/alpha.claims"
echo owed >"$CONF/store/restage-owed/alpha"
printf 'park o/r#50 2026-10-23T12:00:00Z op 1\n' >"$CONF/store/tasks/alpha.order"
printf 'held 40\n' >"$STATE/alpha.lock"; : >"$STATE/calls"
capture tick
t r6-the-order-finishes "1 no" "$(grep -c '^order alpha park o/r 50' "$STATE/calls") $([ -e "$CONF/store/tasks/alpha.order" ] && echo yes || echo no)"
t r6-finished-under-an-owed-restage-not-resumed 0 "$(calls 'cron-resume alpha')"
t r6-the-restage-is-still-owed yes "$([ -e "$CONF/store/restage-owed/alpha" ] && echo yes || echo no)"
t r6-and-says-why 1 "$(grep -c "alpha: its crontab stays paused — it owes a re-stage with its fleet's repository" <<<"$OUT")"
: >"$STATE/alpha.lock"
printf 'park o/r#50 2026-10-23T12:00:00Z op 0\n' >"$CONF/store/tasks/alpha.order"; : >"$STATE/calls"
capture park alpha --abort
t r6-withdrawn-under-an-owed-restage-not-resumed "0 0" "$RC $(calls 'cron-resume alpha')"
rm -rf "$CONF/store/restage-owed" "$CONF/store/tasks"; mkdir -p "$CONF/store/tasks"
# L2: a RUNNING member's owed unpark is retried in its box, and wakes nothing.
printf 'o/r#50 2026-10-23T12:00:00Z op 0\n' >"$CONF/store/tasks/alpha.unboard"
echo 1 >"$STATE/alpha.order-rc"; ht_board '' '' ''; : >"$STATE/calls"
capture tick
t r6-running-owed-unpark-is-retried 1 "$(grep -c '^order alpha unpark o/r 50' "$STATE/calls")"
t r6-running-owed-unpark-wakes-nothing 0 "$(calls 'wake alpha')"
# L3: stopped and at the cap, it is not started for it; from 0, with the board
# half failing each time, it is started exactly TASK_ORDER_MAX_FAILS times —
# woken for nothing while `set-aside` is still on (L4) — and then left.
printf 'o/r#50 2026-10-23T12:00:00Z op 3\n' >"$CONF/store/tasks/alpha.unboard"
echo stopped >"$STATE/alpha.state"; echo stopped >"$STATE/beta.state"; : >"$STATE/calls"
capture tick
t r6-at-the-cap-not-started 0 "$(calls 'start alpha')"
printf 'o/r#50 2026-10-23T12:00:00Z op 0\n' >"$CONF/store/tasks/alpha.unboard"; : >"$STATE/calls"
for _ in 1 2 3 4 5; do echo stopped >"$STATE/alpha.state"; capture tick; done
t r6-started-three-times-then-left "3 3" "$(calls 'start alpha') $(awk '$1 == "o/r#50" { print $4 }' "$CONF/store/tasks/alpha.unboard")"
t r6-a-failed-board-half-wakes-no-session 0 "$(calls 'wake alpha')"
# L4: gone (rc 3), the unpark is withdrawn and nothing is woken for it.
printf 'o/r#50 2026-10-23T12:00:00Z op 0\n' >"$CONF/store/tasks/alpha.unboard"
printf 'o/r#50 2026-10-23T12:00:00Z op\n' >"$CONF/store/tasks/alpha.next"
echo 3 >"$STATE/alpha.order-rc"; echo stopped >"$STATE/alpha.state"; : >"$STATE/calls"
capture tick
t r6-gone-is-withdrawn-and-wakes-nothing "1 no 0" "$(calls 'start alpha') $([ -s "$CONF/store/tasks/alpha.unboard" ] && echo yes || echo no) $(calls 'wake alpha')"
rm -f "$STATE/alpha.order-rc"; rm -rf "$CONF/store/tasks"; echo running >"$STATE/beta.state"
# --- review round 7 (#1013) -------------------------------------------------
# L-a: a running member that owes a re-stage (#1014) is not woken by an
# unpark: recorded, it is taken up once re-staged.
mkdir -p "$CONF/store/tasks" "$CONF/store/restage-owed"; echo owed >"$CONF/store/restage-owed/alpha"
echo running >"$STATE/alpha.state"; printf 'o/r#50\n' >"$STATE/alpha.claims"
printf 'o/r#50 2026-10-23T12:00:00Z op\n' >"$CONF/store/tasks/alpha.parked"; : >"$STATE/calls"
capture unpark alpha o/r#50
t r7-owed-restage-unpark-recorded "0 1" "$RC $(grep -c '^o/r#50 ' "$CONF/store/tasks/alpha.next")"
t r7-owed-restage-unpark-wakes-nothing 0 "$(calls 'wake alpha')"
t r7-and-says-when 1 "$(grep -c "alpha: unparked o/r#50 — its next work, recorded; it is woken for it once re-staged" <<<"$OUT")"
rm -rf "$CONF/store/restage-owed" "$CONF/store/tasks"
rm -rf "$CONF/store/tasks" "$CONF/store/hold" "$CONF/store/intent"/* "$STATE/alpha.claims" "$STATE/alpha.lock" "$STATE/alpha.unparked-done"
echo stopped >"$STATE/alpha.state"
ht_board 'I 13 2026-10-23T13:00:00Z ready -' '' ''

# (5) dry run acts on nothing
echo stopped >"$STATE/alpha.state"; echo stopped >"$STATE/gamma.state"; rm -f "$CONF/store/wake"/alpha.*; : >"$STATE/calls"
capture tick --dry-run
t tick-dry-run-says-what-it-would-start 1 "$(grep -c 'alpha: starting why=ready#o/r#13' <<<"$OUT")"
t tick-dry-run-starts-nothing 0 "$(calls 'start ')"
t tick-dry-run-records-no-digest 0 "$(find "$CONF/store/wake" -name 'alpha.*' 2>/dev/null | wc -l | tr -d ' ')"

# (6) an unreadable board is no change, said once
rm -f "$STATE/board.prs"; : >"$STATE/calls"
capture tick
t tick-an-unreadable-board-is-no-change 1 "$(grep -c 'o/r: board unreadable this tick — no change assumed, and no box is stopped on a tick that could not see the board' <<<"$OUT")"
t tick-an-unreadable-board-names-the-read-and-githubs-reason 1 "$(grep -c '  o/r: the pull requests read failed: GraphQL: Resource not accessible by integration' <<<"$OUT")"
t tick-an-unreadable-board-starts-nothing 0 "$(calls 'start ')"
# ...and stops nothing: a blind tick must not read a dead board as a quiet fleet.
echo running >"$STATE/beta.state"; printf '5\n' >"$STATE/beta.idle"; : >"$STATE/calls"
capture tick
t tick-an-unreadable-board-stops-nobody 0 "$(calls 'down ')"
t tick-an-unreadable-board-says-why-it-did-not-stop 1 "$(grep -c 'beta: idle 5 ticks, but a board was unreadable this tick — not stopped on a blind tick' <<<"$OUT")"
# A host whose gh is not logged in is blind the same way, and says so.
: >"$STATE/calls"
HT_GH_DEAD=1 capture tick
t tick-a-logged-out-host-says-so 1 "$(grep -c 'gh is not logged in on this host' <<<"$OUT")"
t tick-a-logged-out-host-stops-nobody 0 "$(calls 'down ')"
t tick-a-logged-out-host-starts-nobody 0 "$(calls 'start ')"
# A board unreadable for TICK_BLIND_TICKS running ticks is a repository the
# host cannot read, not a hiccup: said, set aside, and the idle box is stopped
# (two blind ticks above, this is the third; the logged-out tick read no
# board). A readable board clears the count.
echo running >"$STATE/beta.state"; printf '5\n' >"$STATE/beta.idle"; : >"$STATE/calls"
capture tick
t tick-a-board-unreadable-for-three-ticks-is-set-aside 1 "$(grep -c 'o/r: board unreadable for 3 ticks — not holding the fleet for it' <<<"$OUT")"
t tick-a-set-aside-board-no-longer-holds-the-idle-stop 1 "$(calls 'down beta')"
t tick-the-blind-count-is-kept 3 "$(cat "$CONF/store/wake/o_r.unreadable")"
ht_board 'P 12 2026-10-23T12:00:00Z codex-bot 0 dan-claude-bot' '' ''
capture tick
t tick-a-readable-board-clears-the-blind-count no "$([ -e "$CONF/store/wake/o_r.unreadable" ] && echo yes || echo no)"
echo stopped >"$STATE/beta.state"; rm -f "$STATE/beta.idle"

# (7) a parked wait in the store wakes a stopped member when its checks conclude
ht_board 'I 99 2026-10-23T10:00:00Z needs-triage -' '' ''
{ printf '::engine 9.9.9\n::integrity current\n::agent claude\n::uptime 1\n::now 2026-10-23T12:00:00Z\n'
  printf '::tickhealthstart\n::tickhealthend\n::tickage 30\n::gh nofail\n::vendor nofail\n::suppression \n::limitdropped 0\n::limitstart\n::limitend\n::cron 1\n::paused 0\n::vitals \n'
  printf '::logstart\n2026-10-23T11:00:00Z duty run start\n::logend\n'
  printf '::statefiles .identity .wait-o_r-7\n::filestart .identity\ndan-claude-bot\n::fileend\n'
  printf '::filestart .wait-o_r-7\no/r 7 h1 2026-10-23T10:00:00Z\n::fileend\n'
  printf '::logfrom 1\n::logtotal 1\n::filestart duty.log\n2026-10-23T11:00:00Z duty run start\n::fileend\n'
} >"$STATE/alpha.record"
CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" ingest --box alpha <"$STATE/alpha.record" >/dev/null
t store-states-lists-the-park ".wait-o_r-7	o/r 7 h1 2026-10-23T10:00:00Z" "$(CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" states --box alpha --prefix .wait-)"
cat >"$SHIM/gh" <<'EOF'
#!/usr/bin/env bash
case "$1 $2" in
  "auth status") [ -z "${HT_GH_DEAD:-}" ] || exit 1; exit 0 ;;
  "issue list") cat "$HT_STATE/board.issues" 2>/dev/null || exit 1 ;;
  "pr list")    cat "$HT_STATE/board.prs" 2>/dev/null || exit 1 ;;
  "api graphql") cat "$HT_STATE/board.discs" 2>/dev/null || exit 1 ;;
  "pr view")    printf '{"headRefOid":"h1","statusCheckRollup":[%s]}\n' "${HT_PR_VIEW:-}" ;;
  *) exit 1 ;;
esac
EOF
chmod +x "$SHIM/gh"
echo stopped >"$STATE/alpha.state"; echo stopped >"$STATE/beta.state"; echo stopped >"$STATE/gamma.state"
rm -f "$CONF/store/wake"/alpha.*; : >"$STATE/calls"
HT_PR_VIEW='' capture tick
t tick-a-concluded-park-starts-the-member 1 "$(grep -c 'alpha: starting why=wait#o/r#7' <<<"$OUT")"
t tick-the-wake-names-the-park "wake alpha wait#o/r#7" "$(grep '^wake alpha' "$STATE/calls" | head -1)"

# (8) the store gives a member's memory back as files, and names the peaks
HT_EXPORT="$TMP/export"; rm -rf "$HT_EXPORT"
t store-export-writes-the-members-files 1 "$(CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" export --box alpha --dir "$HT_EXPORT" >/dev/null; [ -f "$HT_EXPORT/.identity" ] && [ -f "$HT_EXPORT/.wait-o_r-7" ] && echo 1 || echo 0)"
t store-export-identity-round-trips dan-claude-bot "$(cat "$HT_EXPORT/.identity")"
# A box restored from its checkpoint and not yet given its memory back says
# so in its file list (`.memory-pending`): a full pull of it lands the log and
# holds every stored state file and ledger as it was — no week-old ledger
# written over the store's, no park pruned (#763 round 5).
{ printf '::engine 9.9.9\n::integrity current\n::agent claude\n::uptime 1\n::now 2026-10-23T12:00:00Z\n'
  printf '::tickhealthstart\n::tickhealthend\n::tickage 30\n::gh nofail\n::vendor nofail\n::suppression \n::limitdropped 0\n::limitstart\n::limitend\n::cron 1\n::paused 0\n::vitals \n'
  printf '::logstart\n2026-10-23T11:00:00Z duty run start\n::logend\n'
  printf '::statefiles .identity .memory-pending\n::filestart .identity\nold-login\n::fileend\n::filestart .memory-pending\n::fileend\n'
  printf '::logfrom 1\n::logtotal 2\n::filestart duty.log\n2026-10-23T11:00:00Z duty run start\n2026-10-23T12:30:00Z duty run start\n::fileend\n'
} >"$STATE/alpha.pending.record"
HT_PENDING_OUT="$(CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" ingest --box alpha <"$STATE/alpha.pending.record")"
t store-a-pending-pull-says-so 1 "$(grep -c 'memory pending' <<<"$HT_PENDING_OUT")"
t store-a-pending-pull-prunes-no-park ".wait-o_r-7	o/r 7 h1 2026-10-23T10:00:00Z" "$(CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" states --box alpha --prefix .wait-)"
t store-a-pending-pull-writes-no-state-file dan-claude-bot "$(CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" state --box alpha --name .identity)"
t store-the-marker-itself-is-never-stored 1 "$(CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" state --box alpha --name .memory-pending >/dev/null 2>&1; echo $?)"
# The host's own hold does the same with no marker on the box (#763 round
# 6: the box's marker expires after its grace; a retried reset's hold does not).
sed 's/^::statefiles .identity .memory-pending$/::statefiles .identity/; /^::filestart .memory-pending$/{N;d}' "$STATE/alpha.pending.record" >"$STATE/alpha.held.record"
CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" memory-hold --box alpha
HT_HELD_OUT="$(CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" ingest --box alpha <"$STATE/alpha.held.record")"
t store-a-held-pull-says-so 1 "$(grep -c 'memory pending' <<<"$HT_HELD_OUT")"
t store-a-held-pull-prunes-no-park 1 "$(CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" states --box alpha --prefix .wait- | grep -c .)"
CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" memory-release --box alpha
HT_HELD_OUT="$(CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" ingest --box alpha <"$STATE/alpha.held.record")"
t store-a-released-pull-lands-again 0 "$(grep -c 'memory pending' <<<"$HT_HELD_OUT")"
t store-a-released-pull-is-the-truth-again old-login "$(CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" state --box alpha --name .identity)"
t store-a-hold-without-a-store-is-3 3 "$(CREW_CONFIG_DIR="$CONF" CREW_FLOOR_STORE="$TMP/no-store/fleet.sqlite" python3 "$ROOT/fleet-floor/server/floor/store.py" memory-hold --box alpha 2>/dev/null; echo $?)"
t store-a-hold-never-creates-a-store 0 "$([ -e "$TMP/no-store/fleet.sqlite" ] && echo 1 || echo 0)"
# shellcheck disable=SC2016  # the literal text of probe.sh's list
t probe-ships-the-marker 1 "$(grep -cF '"$DUTY_DIR"/.memory-pending "$DUTY_DIR"/.mentions-since' "$ROOT/fleet-floor/server/probe.sh")"
t store-peaks-without-sessions-is-1 1 "$(CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" peaks --box alpha >/dev/null 2>&1; echo $?)"

# ── #765 — crew login: a credential set from stdin, never read back ──────────
echo running >"$STATE/alpha.state"; echo stopped >"$STATE/beta.state"; : >"$STATE/calls"
OUT="$(printf 'ghp_SECRETTOKEN\n' | run_crew login alpha gh 2>&1)"; RC=$?
t login-gh-sets-and-says-the-login 0 "$RC"
t login-the-verdict-is-the-boxs "  alpha: gh: set — logged in as dan-claude-bot" "$OUT"
t login-the-header-names-service-and-kind 1 "$(grep -c '^login alpha gh token$' "$STATE/calls")"
t login-the-secret-arrives-as-stdin ghp_SECRETTOKEN "$(cat "$STATE/alpha.secret")"
t login-the-secret-is-in-no-argv 0 "$(grep -c SECRETTOKEN "$STATE/calls")"
t login-the-journal-names-who-and-what 1 "$(grep -c ' actor=cli:.* box=alpha service=gh kind=token ok=yes verdict=gh: set — logged in as dan-claude-bot$' "$CONF/.credentials-journal.log")"
t login-the-journal-never-holds-the-secret 0 "$(grep -c SECRETTOKEN "$CONF/.credentials-journal.log")"
OUT="$(printf 'sk-ant-oat01-SECRETAGENT\n' | run_crew login alpha agent 2>&1)"; RC=$?
t login-an-agent-defaults-to-its-first-kind 1 "$(grep -c '^login alpha agent oauth-token$' "$STATE/calls")"
t login-an-agent-verdict-is-said 0 "$RC"
touch "$STATE/alpha.unhired"
OUT="$(printf 'sk-x\n' | run_crew login alpha agent 2>&1)"; RC=$?
t login-an-unhired-box-is-told-the-order 1 "$(grep -c 'alpha is not hired yet — its agent credential is set against the profile hire installs: crew hire alpha, then crew login alpha agent' <<<"$OUT")"
t login-an-unhired-box-sets-nothing 1 "$RC"
rm -f "$STATE/alpha.unhired"
touch "$STATE/alpha.mute"
OUT="$(printf 'sk-x\n' | run_crew login alpha agent 2>&1)"; RC=$?
t login-a-box-that-does-not-answer-is-not-called-unhired 1 "$(grep -c 'alpha did not answer — nothing set' <<<"$OUT")"
rm -f "$STATE/alpha.mute"
OUT="$(printf 'x\n' | run_crew login alpha agent cookie 2>&1)"; RC=$?
t login-a-kind-the-agent-does-not-take-is-a-usage-error 2 "$RC"
t login-the-refusal-lists-the-kinds 1 "$(grep -c 'agent on alpha takes: oauth-token api-key credentials-json' <<<"$OUT")"
OUT="$(printf 'x\n' | run_crew login beta gh 2>&1)"; RC=$?
t login-a-stopped-box-is-refused 1 "$RC"
t login-a-stopped-box-is-said 1 "$(grep -c 'beta is not running — start it first' <<<"$OUT")"
OUT="$(printf '\n' | run_crew login alpha gh 2>&1)"; RC=$?
t login-nothing-read-sets-nothing 1 "$RC"
# A gold is cut credential-free: an agent login refuses it as gh's does
# (round 10) — the carry's export is the list of where credentials live.
echo running >"$STATE/alpha.state"; printf 'a banner\nCREDS1 Q1JFRFM= -\n' >"$STATE/alpha.creds-export"
OUT="$(run_crew gold alpha 2>&1)"; RC=$?
t gold-an-agent-credential-refuses-the-cut 1 "$RC"
t gold-the-refusal-names-it 1 "$(grep -c 'alpha holds credentials (an agent login or ~/.config/crew/credentials.env) — golds are cut PRE-login' <<<"$OUT")"
# A box whose export answered nothing (a login shell that died first), or
# said it could not read, is not a gold's to judge either (round 14).
: >"$STATE/alpha.creds-export"
OUT="$(run_crew gold alpha 2>&1)"; RC=$?
t gold-a-box-that-answers-nothing-refuses-the-cut 1 "$RC"
t gold-...-said-as-could-not-tell 1 "$(grep -c 'alpha: could not tell whether it holds credentials' <<<"$OUT")"
printf 'CREDS-FAIL credentials.env did not read\n' >"$STATE/alpha.creds-export"
OUT="$(run_crew gold alpha 2>&1)"; RC=$?
t gold-an-unreadable-env-refuses-the-cut 1 "$RC"
rm -f "$STATE/alpha.creds-export"
echo stopped >"$STATE/alpha.state"
OUT="$(run_crew gold alpha 2>&1)"; RC=$?
t gold-a-stopped-box-is-told-to-start 1 "$(grep -c 'alpha is not running — start it first (box start alpha)' <<<"$OUT")"
echo running >"$STATE/alpha.state"
t help-names-login 1 "$(run_crew help 2>&1 | grep -c "^  login  *Set a member's GitHub or agent credential")"

# --- wiring pins ----------------------------------------------------------------
t crontab-example-runs-the-host-tick 1 "$(grep -c 'crew tick' "$ROOT/shared/host-crontab.example")"
t the-floor-reads-the-one-pause-shell 1 "$(grep -c '_host_shell_block("PAUSE_SH")' "$ROOT/fleet-floor/server/floor/actions.py")"
t exactly-one-copy-of-the-pause-shell 1 "$(grep -rl "sed -E 's|^(\[^#\].\*tick" "$ROOT/shared" "$ROOT/cli" "$ROOT/fleet-floor/server" | wc -l | tr -d ' ')"
t help-names-the-tick 1 "$(run_crew help 2>&1 | grep -c '^  tick ')"


# ── the adversarial review's gaps (#763): a busy box, a frozen breaker, a pause that holds, triage's idle rule ──
ht_board 'I 12 2026-10-23T10:00:00Z ready -' '' ''
# alpha's ledger already holds #12 (a full pull is the truth, so the row is
# shipped again here): the board gives it no reason, which is what makes
# its idle counter the thing on trial.
ht_record alpha dan-claude-bot 'o/r#12 2026-10-23T10:00:00Z'; ht_record beta codex-bot; ht_record gamma triage-bot
rm -f "$CONF/store/wake"/* "$CONF/store/paused"/* "$CONF/store/intent"/* "$CONF/store/logout"/* "$STATE"/*.lock "$STATE"/*.idle
# (1) a running box past the idle threshold whose duty lock is HELD is never stopped
echo running >"$STATE/alpha.state"; echo stopped >"$STATE/beta.state"; echo stopped >"$STATE/gamma.state"
printf '4\n' >"$STATE/alpha.idle"; printf '90\n' >"$STATE/alpha.lock"
for n in alpha beta gamma; do printf 'x\n' >"$CONF/store/wake/$n.o_r.digest"; done
: >"$STATE/calls"
capture tick
t busy-an-idle-counter-past-the-threshold-is-probed 1 "$(calls 'probe alpha')"
t busy-a-held-lock-is-not-stopped 0 "$(calls 'down alpha')"
t busy-the-refusal-is-named 1 "$(grep -c 'alpha: idle 4 ticks, but a duty holds its lock (busy) — not stopped mid-session' <<<"$OUT")"
rm -f "$STATE/alpha.lock"; : >"$STATE/calls"
capture tick
t busy-once-idle-it-is-stopped "drain alpha|down alpha" "$(grep -E '^(drain|down) ' "$STATE/calls" | paste -sd'|' -)"
# (2) a breaker tripped in the store's copy vetoes only a RUNNING box: a
# stopped one is started for the work, and its own gate decides.
{ printf '::engine 9.9.9\n::integrity current\n::agent claude\n::uptime 1\n::now 2026-10-23T12:00:00Z\n'
  printf '::tickhealthstart\n::tickhealthend\n::tickage 30\n::gh nofail\n::vendor nofail\n::suppression \n::limitdropped 0\n::limitstart\n::limitend\n::cron 1\n::paused 0\n::vitals \n'
  printf '::logstart\n2026-10-23T11:00:00Z duty run start\n::logend\n'
  printf '::statefiles .identity .session-terminal.build\n::filestart .identity\ndan-claude-bot\n::fileend\n'
  printf '::filestart .session-terminal.build\n3\ttripped\t9\tno\t0\t0\n::fileend\n'
  printf '::logfrom 1\n::logtotal 1\n::filestart duty.log\n2026-10-23T11:00:00Z duty run start\n::fileend\n'
} >"$STATE/alpha.record"
CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" ingest --box alpha <"$STATE/alpha.record" >/dev/null
ht_board 'I 14 2026-10-23T14:00:00Z ready -' '' ''
echo stopped >"$STATE/alpha.state"; rm -f "$CONF/store/wake"/alpha.* "$STATE/alpha.idle"; : >"$STATE/calls"
capture tick
t breaker-a-stopped-box-is-not-vetoed-by-the-stores-copy 0 "$(grep -c 'alpha: veto ready#o/r#14:breaker-build' <<<"$OUT")"
t breaker-a-stopped-box-is-started-for-the-work 1 "$(calls 'start alpha')"
ht_board 'I 15 2026-10-23T15:00:00Z ready -' '' ''
rm -f "$CONF/store/wake"/alpha.*; : >"$STATE/calls"
capture tick
t breaker-a-running-box-is-vetoed-while-its-gate-holds 1 "$(grep -c 'alpha: veto ready#o/r#15:breaker-build' <<<"$OUT")"
# (3) a pause holds: a paused box that is running is drained and stopped, and
# never counts toward the cap.
echo running >"$STATE/alpha.state"; printf '0\n' >"$STATE/alpha.idle"
: >"$STATE/calls"
capture stop alpha
t stop-an-idle-running-member-is-drained-and-stopped-at-once "drain alpha|down alpha" "$(grep -E '^(drain|down) alpha' "$STATE/calls" | paste -sd'|' -)"
t stop-the-hold-is-said 1 "$(grep -c 'alpha: held — the host tick will not start it' <<<"$OUT")"
# ...and off the cap: with room for ONE, a held member that is stopped does
# not hold a member with work; the member starts.
printf 'FLEET_MAX_RUNNING=1\n' >>"$CONF/fleet.conf"
echo stopped >"$STATE/alpha.state"; echo stopped >"$STATE/beta.state"; echo stopped >"$STATE/gamma.state"
ht_board 'P 21 2026-10-23T16:00:00Z someone 0 codex-bot' '' ''
rm -f "$CONF/store/wake"/beta.*; : >"$STATE/calls"
capture tick
t stop-a-held-stopped-member-is-off-the-cap 0 "$(grep -c 'beta: held' <<<"$OUT")"
t stop-the-member-with-work-starts-beside-a-held-one 1 "$(calls 'start beta')"
printf 'FLEET_MAX_RUNNING=2\n' >>"$CONF/fleet.conf"
echo stopped >"$STATE/beta.state"
capture start alpha
# (4) triage's coarse board reason: a running triage box the movement bought
# nothing for, IDLE_TICKS_BEFORE_STOP times, is not woken for it again and
# is stopped; a precise reason is never set aside this way. The movement here
# is a discussion and a labelled issue — nothing untriaged, so only `board#`.
ht_board 'I 16 2026-10-23T16:00:00Z ready -' '' 'D 6 2026-10-23T16:00:00Z'
echo stopped >"$STATE/alpha.state"; echo running >"$STATE/gamma.state"; printf '2\n' >"$STATE/gamma.idle"
# The record the drain lands carries the count too, as the real probe's does.
ht_record gamma triage-bot '' 2
rm -f "$CONF/store/wake"/gamma.* "$STATE/gamma.lock"; : >"$STATE/calls"
capture tick
t triage-a-board-move-that-bought-nothing-is-not-a-wake 1 "$(grep -c 'gamma: the board moved, but 2 idle ticks bought nothing for triage — not woken for it again' <<<"$OUT")"
t triage-the-box-is-then-stopped "drain gamma|down gamma" "$(grep -E '^(drain|down) gamma' "$STATE/calls" | paste -sd'|' -)"
t triage-no-wake-was-written 0 "$(calls 'wake gamma')"
# ...and STAYS stopped on the next coarse move: the count the drain landed in
# the store is read for a stopped box too, so the board moving again does not
# boot it to be stopped two ticks later (#763 re-review: start/stop churn).
echo stopped >"$STATE/gamma.state"
ht_board 'I 16 2026-10-23T16:00:00Z ready -' '' 'D 7 2026-10-23T17:00:00Z'
: >"$STATE/calls"
capture tick
t triage-a-stopped-box-is-not-started-for-the-same-coarse-reason 0 "$(calls 'start gamma')"
t triage-the-stored-idle-count-is-what-says-so 1 "$(grep -c 'gamma: the board moved, but 2 idle ticks bought nothing for triage — not woken for it again' <<<"$OUT")"
# ...but a NEW needs-triage issue is triage's own item, precise, and starts
# the box whatever the stored count says (#763 round 3: with only the coarse
# reason, an idle-stopped triage box was never woken for new issues again).
ht_board $'I 16 2026-10-23T16:00:00Z ready -\nI 17 2026-10-23T17:30:00Z needs-triage -' '' 'D 7 2026-10-23T17:00:00Z'
: >"$STATE/calls"
capture tick
t triage-a-new-untriaged-issue-starts-the-stopped-box 1 "$(calls 'start gamma')"
t triage-the-start-names-the-issue 1 "$(grep -c 'gamma: starting why=triage#o/r#17,board#o/r' <<<"$OUT")"
t triage-the-stored-count-is-not-the-last-word 0 "$(grep -c 'gamma: the board moved, but 2 idle ticks bought nothing for triage' <<<"$OUT")"
# ...and once triage's ledger names that issue at its timestamp (a session
# looked at it and left it for a person), the same board does not boot it.
echo stopped >"$STATE/gamma.state"
ht_record gamma triage-bot 'o/r#17 2026-10-23T17:30:00Z' 2
rm -f "$CONF/store/wake"/gamma.*; : >"$STATE/calls"
capture tick
t triage-an-issue-its-ledger-holds-does-not-boot-it 0 "$(calls 'start gamma')"
t triage-the-ledger-veto-is-said 1 "$(grep -c 'gamma: veto triage#o/r#17:seen' <<<"$OUT")"
# A RUNNING box's ledgers are read live off the box: the store's copy is as
# old as its last drain or poll, so with the store's copy alone a running
# triage box on a busy board kept an unvetoed triage# for an issue its session
# had already left for a person — woken every tick, never idle-stopped (#763
# round 4). First the store's stale copy alone (the box answers no ledger)...
echo running >"$STATE/gamma.state"; printf '2\n' >"$STATE/gamma.idle"
ht_record gamma triage-bot '' 2
rm -f "$STATE/gamma.ledger" "$CONF/store/wake"/gamma.* "$STATE/gamma.lock"; : >"$STATE/calls"
ht_board $'I 16 2026-10-23T16:00:00Z ready -\nI 17 2026-10-23T17:30:00Z needs-triage -' '' 'D 8 2026-10-23T18:00:00Z'
capture tick
t triage-with-no-live-ledger-the-running-box-is-woken 1 "$(grep -c 'gamma: woke (running) why=triage#o/r#17,board#o/r' <<<"$OUT")"
t triage-the-ledger-was-asked-of-the-box 1 "$(calls 'ledger gamma')"
# ...then the box's own ledger names the issue: vetoed, the coarse reason set
# aside on the idle count, and the box stopped as idle.
printf 'o/r#17 2026-10-23T17:30:00Z\n' >"$STATE/gamma.ledger"
ht_board $'I 16 2026-10-23T16:00:00Z ready -\nI 17 2026-10-23T17:30:00Z needs-triage -' '' 'D 9 2026-10-23T18:30:00Z'
rm -f "$CONF/store/wake"/gamma.*; : >"$STATE/calls"
capture tick
t triage-a-running-boxs-live-ledger-vetoes-the-item 1 "$(grep -c 'gamma: veto triage#o/r#17:seen' <<<"$OUT")"
t triage-the-stale-store-copy-does-not-keep-it-awake 0 "$(calls 'wake gamma')"
t triage-the-box-is-then-stopped-as-idle "drain gamma|down gamma" "$(grep -E '^(drain|down) gamma' "$STATE/calls" | paste -sd'|' -)"
# The label names are the conf's, loaded by the tick (#763 round 4: the tick
# read five numeric knobs and wake_untriaged fell back to the defaults, so a
# fleet that renamed `ready` saw every ready issue as a stray for triage and
# woke the triage box on every tick). A renamed `ready` is the builder's
# queue and nobody's stray.
printf 'LABEL_READY=lista\n' >>"$CONF/fleet.conf"
echo stopped >"$STATE/gamma.state"; echo stopped >"$STATE/alpha.state"
ht_board 'I 18 2026-10-23T19:00:00Z lista -' '' ''
rm -f "$CONF/store/wake"/gamma.* "$CONF/store/wake"/alpha.*; : >"$STATE/calls"
capture tick
t labels-a-renamed-ready-is-not-a-stray-for-triage 0 "$(grep -c 'triage#o/r#18' <<<"$OUT")"
t labels-the-triage-box-is-not-started-for-it 0 "$(calls 'start gamma')"
t labels-a-renamed-ready-is-the-builders-queue 1 "$(grep -c 'alpha: starting why=ready#o/r#18' <<<"$OUT")"

# (4b) #981: a review request rests on the head's CI. The reviewer's box
# holds a request until CI at the head has run and passed, and CI finishing
# moves no updatedAt: a reviewer set aside as `passed` on a red head (a red
# hold is idle; a CI wait is not) must be woken when it goes green, by the
# context, as a pr# is.
echo stopped >"$STATE/alpha.state"; echo running >"$STATE/beta.state"; echo stopped >"$STATE/gamma.state"
printf '0\n' >"$STATE/beta.idle"; ht_record beta codex-bot '' 0
rm -f "$CONF/store/wake"/beta.*; : >"$STATE/calls"
ht_board '' 'P 40 2026-10-23T18:00:00Z someone 0 codex-bot ok red - - red' ''
capture tick
t review-981-the-request-wakes-the-reviewer 1 "$(grep -c 'beta: woke (running) why=review#o/r#40' <<<"$OUT")"
t review-981-the-wake-rests-on-the-reviewers-grade 1 "$(grep -c '^review#o/r#40 2026-10-23T18:00:00Z 0 red$' "$CONF/store/wake/beta.woken")"
# Its ticks buy nothing (the box holds the red head); an unrelated move.
printf '2\n' >"$STATE/beta.idle"; ht_record beta codex-bot '' 2
ht_board 'I 41 2026-10-23T18:05:00Z blocked -' 'P 40 2026-10-23T18:00:00Z someone 0 codex-bot ok red - - red' ''
: >"$STATE/calls"
capture tick
t review-981-the-held-request-is-set-aside 1 "$(grep -c 'beta: veto review#o/r#40:passed' <<<"$OUT")"
# CI goes green at the same updatedAt: a changed context, so a new reason.
ht_board 'I 41 2026-10-23T18:05:00Z blocked -' 'P 40 2026-10-23T18:00:00Z someone 0 codex-bot ok ok - - green' ''
: >"$STATE/calls"
capture tick
t review-981-green-re-wakes-the-reviewer 1 "$(grep -cE 'beta: (woke \(running\)|starting) why=review#o/r#40' <<<"$OUT")"
t review-981-green-is-not-passed 0 "$(grep -c 'beta: veto review#o/r#40:passed' <<<"$OUT")"
echo stopped >"$STATE/beta.state"; rm -f "$CONF/store/wake"/beta.*

# (5) the builder's coarse reasons (#763 round 5): an open PR of its own with
# no round owed, and a ready issue it cannot take while that PR holds its
# slot, are answered by no ledger. A member the host woke for exactly that
# (reason, timestamp) and that idled past the threshold since has looked:
# set aside as `passed`, the box idle-stopped, and not restarted on an
# unrelated move — until the PR itself moves.
echo running >"$STATE/alpha.state"; echo stopped >"$STATE/gamma.state"; printf '0\n' >"$STATE/alpha.idle"
ht_record alpha dan-claude-bot '' 0
rm -f "$CONF/store/wake"/alpha.* "$STATE/alpha.lock" "$STATE/alpha.ledger"; : >"$STATE/calls"
ht_board 'I 18 2026-10-23T19:00:00Z lista -' 'P 30 2026-10-23T19:10:00Z dan-claude-bot 0 -' ''
capture tick
t passed-the-first-wake-is-for-the-pr 1 "$(grep -c 'alpha: woke (running) why=ready#o/r#18,pr#o/r#30' <<<"$OUT")"
t passed-the-wake-is-remembered-with-its-idle-count 1 "$(grep -c '^pr#o/r#30 2026-10-23T19:10:00Z 0 -/-$' "$CONF/store/wake/alpha.woken")"
t passed-the-running-boxs-states-are-read-live 1 "$(calls 'states alpha')"
# The box's ticks buy nothing; an unrelated issue moves.
printf '2\n' >"$STATE/alpha.idle"; ht_record alpha dan-claude-bot '' 2
ht_board $'I 18 2026-10-23T19:00:00Z lista -\nI 31 2026-10-23T19:20:00Z blocked -' 'P 30 2026-10-23T19:10:00Z dan-claude-bot 0 -' ''
: >"$STATE/calls"
capture tick
t passed-the-pr-is-set-aside 1 "$(grep -c 'alpha: veto pr#o/r#30:passed' <<<"$OUT")"
t passed-the-ready-issue-too 1 "$(grep -c 'alpha: veto ready#o/r#18:passed' <<<"$OUT")"
t passed-no-wake 0 "$(calls 'wake alpha')"
t passed-the-builder-is-idle-stopped "drain alpha|down alpha" "$(grep -E '^(drain|down) alpha' "$STATE/calls" | paste -sd'|' -)"
# Stopped, its stored count says idle; another unrelated move does not boot it.
ht_board $'I 18 2026-10-23T19:00:00Z lista -\nI 31 2026-10-23T19:40:00Z blocked -' 'P 30 2026-10-23T19:10:00Z dan-claude-bot 0 -' ''
: >"$STATE/calls"
capture tick
t passed-a-stopped-builder-is-not-restarted-on-an-unrelated-move 0 "$(calls 'start alpha')"
# The PR moves (a review landed): a new timestamp is a new reason.
ht_board $'I 18 2026-10-23T19:00:00Z lista -\nI 31 2026-10-23T19:40:00Z blocked -' 'P 30 2026-10-23T20:00:00Z dan-claude-bot 0 -' ''
: >"$STATE/calls"
capture tick
t passed-the-pr-moving-starts-it 1 "$(grep -c 'alpha: starting why=pr#o/r#30' <<<"$OUT")"
# The PR MERGES with the ready issue set aside (#763 round 6): the issue's
# timestamp never moved, but the slot the builder passed on it for is free —
# the context it was passed in changed, so it starts the box.
printf '3\n' >"$STATE/alpha.idle"; ht_record alpha dan-claude-bot '' 3
: >"$STATE/calls"
capture tick
t passed-idle-again-the-builder-stops "drain alpha|down alpha" "$(grep -E '^(drain|down) alpha' "$STATE/calls" | paste -sd'|' -)"
ht_board $'I 18 2026-10-23T19:00:00Z lista -\nI 31 2026-10-23T19:40:00Z blocked -' '' ''
: >"$STATE/calls"
capture tick
t passed-a-merged-pr-frees-the-ready-issue 1 "$(grep -c 'alpha: starting why=ready#o/r#18$' <<<"$OUT")"
# A PR that turns CONFLICTING (main moved: a rebase owed) at the same
# updatedAt is new work too: its row carries the merge state and checks.
printf '0\n' >"$STATE/alpha.idle"; ht_record alpha dan-claude-bot '' 0
ht_board $'I 18 2026-10-23T19:00:00Z lista -\nI 31 2026-10-23T19:40:00Z blocked -' 'P 32 2026-10-23T21:00:00Z dan-claude-bot 0 - ok ok' ''
: >"$STATE/calls"
capture tick
t passed-a-new-pr-wakes-the-builder 1 "$(grep -c 'alpha: woke (running) why=ready#o/r#18,pr#o/r#32' <<<"$OUT")"
t passed-the-ctx-is-remembered 1 "$(grep -c '^pr#o/r#32 2026-10-23T21:00:00Z 0 ok/ok$' "$CONF/store/wake/alpha.woken")"
printf '3\n' >"$STATE/alpha.idle"; ht_record alpha dan-claude-bot '' 3
: >"$STATE/calls"
capture tick
t passed-idle-the-builder-stops-once-more 1 "$(calls 'down alpha')"
ht_board $'I 18 2026-10-23T19:00:00Z lista -\nI 31 2026-10-23T19:40:00Z blocked -' 'P 32 2026-10-23T21:00:00Z dan-claude-bot 0 - conflict ok' ''
: >"$STATE/calls"
capture tick
t passed-a-conflicting-pr-starts-the-builder 1 "$(grep -c 'alpha: starting why=pr#o/r#32$' <<<"$OUT")"
t passed-the-ready-issue-stays-passed-while-the-pr-holds-the-slot 1 "$(grep -c 'alpha: veto ready#o/r#18:passed' <<<"$OUT")"
# GitHub recomputing after main moves answers UNKNOWN: read as the PR's last
# definite state, so it flaps nothing (#763 round 7) — the box just started
# for the conflict idles, is stopped, and an UNKNOWN does not boot it again.
printf '3\n' >"$STATE/alpha.idle"; ht_record alpha dan-claude-bot '' 3
: >"$STATE/calls"
capture tick
t settle-the-builder-stops-after-the-conflict 1 "$(calls 'down alpha')"
ht_board $'I 18 2026-10-23T19:00:00Z lista -\nI 31 2026-10-23T19:40:00Z blocked -' 'P 32 2026-10-23T21:00:00Z dan-claude-bot 0 - unknown ok' ''
: >"$STATE/calls"
capture tick
t settle-an-unknown-merge-state-is-the-last-known 0 "$(calls 'start alpha')"
t settle-the-cache-remembers-the-conflict 1 "$(grep -c '^32 conflict$' "$CONF/store/wake/o_r.merge")"
# #981: the cache is the sentinel's list of open PRs — each with its head
# when the row carries one, and a `# truncated` line when the read hit the
# PR limit, so a PR past it is never read as closed.
ht_board $'I 18 2026-10-23T19:00:00Z lista -' $'P 32 2026-10-23T21:00:00Z dan-claude-bot 0 - conflict ok - - - 0123abcd\nP 33 2026-10-23T21:00:00Z au 0 - ok ok - - - -' ''
capture tick
t settle-981-the-cache-keeps-the-head "32 conflict 0123abcd|33 ok" "$(sort "$CONF/store/wake/o_r.merge" | paste -sd'|' -)"
WAKE_PR_LIMIT=2 capture tick
t settle-981-a-read-at-the-limit-is-marked 1 "$(grep -c '^# truncated$' "$CONF/store/wake/o_r.merge")"
capture tick
t settle-981-below-the-limit-no-mark 0 "$(grep -c '^# truncated$' "$CONF/store/wake/o_r.merge")"
# A member whose memory the store holds is said on the tick, and a stopped
# one's frozen waits are not read (#763 round 7).
CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" memory-hold --box alpha
: >"$STATE/calls"
capture tick
t held-the-tick-says-the-hold 1 "$(grep -c 'alpha: memory HELD since .* — a reset.s write-back is owed (re-run: crew reset alpha)' <<<"$OUT")"
t held-status-says-the-hold 1 "$(run_crew status alpha 2>&1 | grep -c 'memory HELD since')"
CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" memory-release --box alpha
# A held member at the cap, with members after it (#763 round 8: the hold's
# timestamp was read into the tick's `held` counter — the cap's arithmetic
# then killed the tick before the rest of the roster and the summary).
CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" memory-hold --box alpha
echo stopped >"$STATE/alpha.state"; echo running >"$STATE/beta.state"; echo running >"$STATE/gamma.state"
printf '0\n' >"$STATE/beta.idle"; printf '0\n' >"$STATE/gamma.idle"
ht_board $'I 18 2026-10-23T19:00:00Z lista -\nI 31 2026-10-23T19:40:00Z blocked -\nI 50 2026-10-23T22:00:00Z lista -' 'P 32 2026-10-23T21:00:00Z dan-claude-bot 0 - conflict ok' ''
rm -f "$CONF/store/wake"/alpha.*; : >"$STATE/calls"
capture tick
t cap-a-held-member-at-the-cap-does-not-end-the-tick 0 "$RC"
t cap-the-held-member-is-held-at-the-cap 1 "$(grep -c 'alpha: held — 2 of 2 boxes running' <<<"$OUT")"
t cap-the-members-after-it-are-evaluated 1 "$(grep -c '^  gamma: ' <<<"$OUT")"
t cap-the-summary-counts-the-held-member 1 "$(grep -c '^tick: started 0, woke [0-9]*, held 1, ' <<<"$OUT")"
# ...and a held, STOPPED member's frozen past-due cut does not boot it once
# there is room (its stored files are the checkpoint's).
echo stopped >"$STATE/beta.state"; echo stopped >"$STATE/gamma.state"
ht_board 'I 18 2026-10-23T19:00:00Z lista -' '' ''
# The due cut lands with the hold LIFTED (a held pull lands only the log —
# round 9: with the hold standing here the row tested nothing), then the
# hold stands again.
CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" memory-release --box alpha
HT_EXTRA_FILE=.release-due-o_r HT_EXTRA_BODY="o/r 1" ht_record alpha dan-claude-bot '' 0
t held-the-due-cut-is-in-the-store 1 "$(CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" states --box alpha --prefix .release-due- | grep -c .)"
CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" memory-hold --box alpha
rm -f "$CONF/store/wake"/*; : >"$STATE/calls"
capture tick
t held-a-frozen-due-cut-does-not-boot-it 0 "$(grep -c 'release#o/r' <<<"$OUT")"
# ...and an item it was woken for once, it is not booted for again while the
# hold stands: its frozen idle count cannot grow past the wake's (round 9).
t held-the-item-starts-it-once 1 "$(calls 'start alpha')"
echo stopped >"$STATE/alpha.state"
ht_board $'I 18 2026-10-23T19:00:00Z lista -\nI 31 2026-10-23T23:00:00Z blocked -' '' ''
: >"$STATE/calls"
capture tick
t held-the-same-item-does-not-boot-it-again 0 "$(calls 'start alpha')"
t held-the-same-item-is-passed 1 "$(grep -c 'alpha: veto ready#o/r#18:passed' <<<"$OUT")"
echo running >"$STATE/alpha.state"
t held-a-running-held-box-says-it-on-its-row 1 "$(run_crew status 2>&1 | grep -c '^alpha .*memory HELD since')"
t held-the-summary-says-held-0 1 "$(grep -c '^tick: .* held 0, ' <<<"$OUT")"
t held-status-is-one-line-in-the-table 0 "$(run_crew status 2>&1 | grep -c '^stored:')"
CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" memory-release --box alpha

# (6) a breaker veto leaves the board unread-as-seen (#763 round 5): the
# reason is read again on a quiet board once the breaker clears, instead of
# waiting for the board to move.
echo running >"$STATE/alpha.state"; printf '0\n' >"$STATE/alpha.idle"
HT_EXTRA_FILE=.session-terminal.build HT_EXTRA_BODY=$'1\ttripped' ht_record alpha dan-claude-bot '' 0
rm -f "$CONF/store/wake"/alpha.*; : >"$STATE/calls"
ht_board 'I 40 2026-10-23T21:00:00Z lista -' '' ''
capture tick
t held-the-breaker-vetoes-the-ready-issue 1 "$(grep -c 'alpha: veto ready#o/r#40:breaker-build' <<<"$OUT")"
t held-the-digest-is-not-recorded 0 "$(find "$CONF/store/wake" -name 'alpha.o_r.digest' | wc -l | tr -d ' ')"
ht_record alpha dan-claude-bot '' 0
: >"$STATE/calls"
capture tick
t held-the-quiet-board-is-read-again-once-it-clears 1 "$(grep -c 'alpha: woke (running) why=ready#o/r#40' <<<"$OUT")"
t held-then-the-digest-is-recorded 1 "$(find "$CONF/store/wake" -name 'alpha.o_r.digest' | wc -l | tr -d ' ')"


# (#880) A member whose last run could not log in looked at nothing: the host
# does not set its work aside as `passed`, and says why.
echo running >"$STATE/alpha.state"; echo stopped >"$STATE/gamma.state"; printf '0\n' >"$STATE/alpha.idle"
ht_record alpha dan-claude-bot '' 0
rm -f "$CONF/store/wake"/alpha.* "$STATE/alpha.lock" "$STATE/alpha.ledger"; : >"$STATE/calls"
ht_board 'I 18 2026-10-23T19:00:00Z lista -' 'P 30 2026-10-23T19:10:00Z dan-claude-bot 0 -' ''
capture tick
printf '2\n' >"$STATE/alpha.idle"
HT_LOG_LINE='WARN: cannot resolve own login (gh auth dead?) — nothing to do this tick' ht_record alpha dan-claude-bot '' 2
ht_board $'I 18 2026-10-23T19:00:00Z lista -\nI 31 2026-10-23T19:20:00Z blocked -' 'P 30 2026-10-23T19:10:00Z dan-claude-bot 0 -' ''
: >"$STATE/calls"
capture tick
t auth-dead-sets-nothing-aside 0 "$(grep -c 'alpha: veto .*:passed' <<<"$OUT")"
t auth-dead-says-why 1 "$(grep -c 'alpha: its last run had no working login (gh rejected) — its work is not set aside' <<<"$OUT")"
t auth-dead-its-work-still-wakes-it 1 "$(grep -c 'alpha: woke (running) why=.*pr#o/r#30' <<<"$OUT")"
t store-last-run-is-the-latest-run 2 "$(CREW_CONFIG_DIR="$CONF" python3 "$ROOT/fleet-floor/server/floor/store.py" last-run --box alpha | grep -c .)"


# (#886) A wake re-stages the member's fleet definition, and the tick sets
# nothing aside for a repository the member's box was never staged with.
echo stopped >"$STATE/alpha.state"; echo stopped >"$STATE/gamma.state"; printf '0\n' >"$STATE/alpha.idle"
ht_record alpha dan-claude-bot '' 0
rm -f "$CONF/store/wake"/alpha.* "$STATE/alpha.lock" "$STATE/alpha.ledger" "$CONF/store/staged/alpha.repos"; : >"$STATE/calls"
ht_board 'I 18 2026-10-23T19:00:00Z lista -' 'P 30 2026-10-23T19:10:00Z dan-claude-bot 0 -' ''
capture tick
t restage-a-started-member-is-re-staged 1 "$(calls 'restage alpha')"
t restage-it-records-what-it-staged 1 "$([ -f "$CONF/store/staged/alpha.repos" ] && grep -cx 'o/r' "$CONF/store/staged/alpha.repos" || echo 0)"
t restage-before-the-wake "restage alpha|wake alpha" "$(grep -E '^(restage|wake) alpha' "$STATE/calls" | cut -d' ' -f1,2 | paste -sd'|' -)"
# A running member woken again is re-staged too; a diverged copy is said.
: >"$STATE/alpha.diverged"; : >"$STATE/calls"
ht_board 'I 18 2026-10-23T19:00:00Z lista -' 'P 30 2026-10-23T19:30:00Z dan-claude-bot 0 -' ''
capture tick
t restage-a-running-member-is-re-staged 1 "$(calls 'restage alpha')"
t restage-a-diverged-copy-is-said 1 "$(grep -c 'alpha: re-staged — crew: alpha: repos.txt diverged' <<<"$OUT")"
rm -f "$STATE/alpha.diverged"
# A box staged without the repository: its idle ticks are no verdict there.
printf 'other/repo\n' >"$CONF/store/staged/alpha.repos"
printf '2\n' >"$STATE/alpha.idle"; ht_record alpha dan-claude-bot '' 2
ht_board $'I 18 2026-10-23T19:00:00Z lista -\nI 31 2026-10-23T19:50:00Z blocked -' 'P 30 2026-10-23T19:30:00Z dan-claude-bot 0 -' ''
: >"$STATE/calls"
capture tick
t unstaged-sets-nothing-aside 0 "$(grep -c 'alpha: veto .*:passed' <<<"$OUT")"
t unstaged-says-why 1 "$(grep -c 'alpha: its box was staged without o/r — its work there is not set aside; a wake re-stages it' <<<"$OUT")"

# ── #1061: the operator session's marker, read by the probe the box runs ──
# The marker names one process: its pid, the boot, the pid's start time. A
# reused pid, another boot, a passed deadline or a dead pid is stale: removed,
# never busy. Busy is aged from the session's start, so --force-after applies.
OP="$TMP/ophome"; mkdir -p "$OP/duty"
op_probe() { HOME="$OP" bash -c "$(wake_operator_probe_sh); echo idle"; }
op_mark() { printf '%s\n' "$*" >"$OP/duty/.operator-session.t1"; }
op_kept() { [ -f "$OP/duty/.operator-session.t1" ] && echo kept || echo gone; }
sleep 120 & OP_PID=$!
OP_BOOT="$(cat /proc/sys/kernel/random/boot_id)"; OP_START="$(sed 's/.*) //' "/proc/$OP_PID/stat" | cut -d' ' -f20)"; OP_NOW="$(date +%s)"
op_mark "$OP_PID" "$OP_BOOT" "$OP_START" $((OP_NOW - 30)) $((OP_NOW + 600))
t operator-a-live-session-is-busy-aged-from-its-start 1 "$(op_probe | grep -cxE 'busy 3[0-5]')"
t operator-a-live-sessions-marker-is-kept kept "$(op_kept)"
op_mark "$OP_PID" "$OP_BOOT" $((OP_START + 1)) "$OP_NOW" $((OP_NOW + 600))
t operator-a-reused-pid-is-stale "idle gone" "$(op_probe) $(op_kept)"
op_mark "$OP_PID" other-boot "$OP_START" "$OP_NOW" $((OP_NOW + 600))
t operator-another-boot-is-stale "idle gone" "$(op_probe) $(op_kept)"
op_mark "$OP_PID" "$OP_BOOT" "$OP_START" $((OP_NOW - 900)) $((OP_NOW - 1))
t operator-a-passed-deadline-is-stale "idle gone" "$(op_probe) $(op_kept)"
op_mark "$OP_PID" "$OP_BOOT" "$OP_START" x y
t operator-a-garbled-marker-is-stale "idle gone" "$(op_probe) $(op_kept)"
op_mark "$OP_PID"
t operator-the-old-pid-only-marker-is-stale "idle gone" "$(op_probe) $(op_kept)"
kill "$OP_PID" 2>/dev/null; wait "$OP_PID" 2>/dev/null
op_mark "$OP_PID" "$OP_BOOT" "$OP_START" "$OP_NOW" $((OP_NOW + 600))
t operator-a-dead-session-is-stale "idle gone" "$(op_probe) $(op_kept)"
# The running read's box script (#1061, wake_review_idle_sh), run for real in
# a fake HOME (G4): the count, then `free` or `busy` on a line of its own.
# Busy is a run holding the duty's lock or a live operator's session; both
# are probed before the count is read. A box without flock reads free.
IR="$TMP/idlehome"; mkdir -p "$IR/duty" "$IR/bin" "$IR/noflock"
ir_read() { HOME="$IR" PATH="${1:-$PATH}" bash -c "$(wake_review_idle_sh)" | paste -sd' ' -; }
for c in bash head sed cut cat date rm; do ln -sf "$(command -v "$c")" "$IR/noflock/$c"; done
printf '3\n' >"$IR/duty/.idle-ticks"
t idle-read-free "3 free" "$(ir_read)"
# The holder is the sleep itself (exec), so killing it lets go of the lock.
( exec 9>>"$IR/duty/.duty.lock"; flock -n 9 && exec sleep 30 ) & IR_HOLD=$!
# shellcheck disable=SC2016  # expanded by the inner bash
timeout 10 bash -c 'until ! flock -n "$1" true 2>/dev/null; do sleep 0.05; done' _ "$IR/duty/.duty.lock"
t idle-read-a-held-lock-is-busy "3 busy" "$(ir_read)"
t idle-read-no-flock-reads-free "3 free" "$(ir_read "$IR/noflock")"
kill "$IR_HOLD" 2>/dev/null; wait "$IR_HOLD" 2>/dev/null
sleep 120 & IR_OP=$!
printf '%s %s %s %s %s\n' "$IR_OP" "$OP_BOOT" "$(sed 's/.*) //' "/proc/$IR_OP/stat" | cut -d' ' -f20)" "$(date +%s)" $(($(date +%s) + 600)) >"$IR/duty/.operator-session.t1"
t idle-read-an-operators-session-is-busy "3 busy" "$(ir_read)"
t idle-read-an-operators-session-is-busy-without-flock "3 busy" "$(ir_read "$IR/noflock")"
kill "$IR_OP" 2>/dev/null; wait "$IR_OP" 2>/dev/null
t idle-read-a-stale-marker-is-free-and-gone "3 free 0" "$(ir_read) $(find "$IR/duty" -name '.operator-session.*' | wc -l | tr -d ' ')"
printf '0 operator\n' >"$IR/duty/.idle-ticks"
t idle-read-a-tagged-0-is-read-as-it-is "0 operator free" "$(ir_read)"
rm -f "$IR/duty/.idle-ticks"
t idle-read-no-count-is-an-empty-line " free" "$(ir_read)"
# The probe before the count (G3): a session that ends between them (this
# flock writes its 0 as it answers) is read with its 0, never as the count
# from before it.
# shellcheck disable=SC2016  # expanded by the fake flock, in the box's HOME
printf '#!/bin/sh\nprintf "0\\n" >"$HOME/duty/.idle-ticks"\nexit 0\n' >"$IR/bin/flock"; chmod +x "$IR/bin/flock"
printf '5\n' >"$IR/duty/.idle-ticks"
t idle-read-the-lock-is-probed-before-the-count "0 free" "$(ir_read "$IR/bin:$PATH")"

# A sleeper's comments, as GitHub's REST answers them, through the read's own
# jq: the newer of created and updated, so an edit since the sleep wakes it.
ht1061_commented() { # comments-json -> rc
  ( HT1061_C="$1"; WAKE_FLEET_LOGINS=" "; WAKE_HUMAN=""; WAKE_IGNORE=" "
    wake_gh() { local a prev="" q=""; for a in "$@"; do [ "$prev" = --jq ] && q="$a"; prev="$a"; done; jq -r "$q" <<<"$HT1061_C"; }
    wake_review_commented o/r 61 60 2026-10-24T11:00:00Z && echo 0 || echo 1 )
}
t review-commented-an-edit-since-wakes 0 "$(ht1061_commented '[{"user":{"login":"danmt","type":"User"},"author_association":"MEMBER","created_at":"2026-10-24T10:00:00Z","updated_at":"2026-10-24T12:00:00Z"}]')"
# Its author's standing rides through the read's jq (N3).
t review-commented-a-contributor-does-not 1 "$(ht1061_commented '[{"user":{"login":"danmt","type":"User"},"author_association":"CONTRIBUTOR","created_at":"2026-10-24T12:00:00Z","updated_at":"2026-10-24T12:00:00Z"}]')"
t review-commented-no-standing-does-not 1 "$(ht1061_commented '[{"user":{"login":"danmt","type":"User"},"created_at":"2026-10-24T12:00:00Z","updated_at":"2026-10-24T12:00:00Z"}]')"
t review-commented-an-old-one-does-not 1 "$(ht1061_commented '[{"user":{"login":"danmt","type":"User"},"created_at":"2026-10-24T10:00:00Z","updated_at":"2026-10-24T10:00:00Z"}]')"
t review-commented-an-app-does-not 1 "$(ht1061_commented '[{"user":{"login":"x[bot]","type":"Bot"},"created_at":"2026-10-24T12:00:00Z","updated_at":"2026-10-24T12:00:00Z"}]')"
t review-commented-a-ghost-does-not 1 "$(ht1061_commented '[{"user":null,"created_at":"2026-10-24T12:00:00Z","updated_at":"2026-10-24T12:00:00Z"}]')"
# The logins are read once a tick under the CLI's errexit: a fleet that
# names none is no error.
t review-fleet-logins-none-is-no-error "0 [  ] [ claassistant ]" \
  "$(bash -c 'set -euo pipefail; source "$1"; wake_fleet_logins_load; echo "$? [$WAKE_FLEET_LOGINS] [$WAKE_IGNORE]"' _ "$ROOT/shared/lib/host/wake.sh")"

# ── #1061: a builder sleeps while its PR awaits review ─────────────────────
# The idle stop names the sleep `awaiting-review` when the builder's one PR
# waits on its reviewers (<config>/store/in-review/<member>), and that sleep
# wakes for the PR needing the builder again, never for a label or a bot.
# The board's gh: a sleeper's comments, one REST read per thread
# (board.comments.<n>, the lines gh's --jq makes; board.comments-rc.<n> makes
# that read exit 1 after printing them), a direct read of its PR
# (board.direct), and a parked wait whose checks still run (pr view: pending).
cat >"$SHIM/gh" <<'GH'
#!/usr/bin/env bash
case "$1 $2" in
  "auth status") exit 0 ;;
  "issue list") cat "$HT_STATE/board.issues" 2>/dev/null || exit 1 ;;
  "pr list")    cat "$HT_STATE/board.prs" 2>/dev/null || exit 1 ;;
  "api graphql") case "$*" in
      *'pullRequest(number'*) echo "direct $*" >>"$HT_STATE/calls"; cat "$HT_STATE/board.direct" 2>/dev/null || exit 1 ;;
      *) echo "graphql $*" >>"$HT_STATE/calls"; cat "$HT_STATE/board.discs" 2>/dev/null || exit 1 ;;
    esac ;;
  "api --paginate")
    n="${3#repos/*/issues/}"; n="${n%%/*}"; echo "comments $n $3" >>"$HT_STATE/calls"
    cat "$HT_STATE/board.comments.$n" 2>/dev/null
    [ ! -e "$HT_STATE/board.comments-rc.$n" ] || exit 1 ;;
  "pr view")    printf '{"headRefOid":"h1","statusCheckRollup":[{"status":"IN_PROGRESS","conclusion":null}]}\n' ;;
  *) exit 1 ;;
esac
GH
chmod +x "$SHIM/gh"
mkdir -p "$CONF/store/staged"; printf 'o/r\n' >"$CONF/store/staged/alpha.repos"
printf 'FLEET_BENCH="panelist"\n' >>"$CONF/fleet.conf"
echo stopped >"$STATE/beta.state"; echo stopped >"$STATE/gamma.state"
ht_record gamma triage-bot '' 3; ht_record beta codex-bot '' 3
RS_FILE="$CONF/store/in-review/alpha"
RS_I='I 60 2026-10-24T09:00:00Z claimed dan-claude-bot'
RS_P='P 61 2026-10-24T10:00:00Z dan-claude-bot 0 - ok ok - 60 green h1 -'
RS_CTX='ok/ok/-'
rs_has() { [ -f "$RS_FILE" ] && echo 1 || echo 0; }
# rs_idle_stop ISSUES PRS — alpha running and woken for this board, then idle
# past the threshold on the same board: the tick that idle-stops it, or not.
rs_idle_stop() {
  echo running >"$STATE/alpha.state"; printf '0\n' >"$STATE/alpha.idle"; ht_record alpha dan-claude-bot '' 0
  rm -f "$CONF/store/wake"/alpha.* "$RS_FILE" "$STATE/alpha.lock" "$STATE/alpha.operator" "$STATE/alpha.live" "$STATE"/board.comments*
  ht_board "$1" "$2" ''
  : >"$STATE/calls"; capture tick
  printf '3\n' >"$STATE/alpha.idle"; ht_record alpha dan-claude-bot '' 3
  : >"$STATE/calls"; capture tick
}
# rs_asleep [REF] [ISSUE] — alpha asleep in review of o/r#61 (claimed issue
# 60) since a fixed time, its board unseen (a new digest), no comment.
rs_asleep() {
  echo stopped >"$STATE/alpha.state"; ht_record alpha dan-claude-bot '' 3
  rm -f "$CONF/store/wake"/alpha.* "$STATE"/board.comments* "$STATE/board.direct" "$STATE/alpha.reset-fail"; mkdir -p "${RS_FILE%/*}"
  printf '%s 2026-10-24T11:00:00Z %s %s\n' "${1:-o/r#61}" "${2:-60}" "$RS_CTX" >"$RS_FILE"
  : >"$STATE/calls"
}
rs_comment() { # TYPE LOGIN AT [THREAD] [ASSOCIATION] — one comment (updated at AT), on the claimed issue by default, by a collaborator by default
  printf '%s %s %s %s\n' "$2" "$1" "$3" "${5:-COLLABORATOR}" >>"$STATE/board.comments.${4:-60}"
}

# The trigger: one open PR, ready, green, mergeable, nothing owed, idle.
rs_idle_stop "$RS_I" "$RS_P"
t review-sleep-the-builder-is-idle-stopped 1 "$(calls 'down alpha')"
t review-sleep-the-sleep-is-awaiting-review "o/r#61 60 $RS_CTX" "$(awk '{print $1, $3, $4}' "$RS_FILE" 2>/dev/null)"
# It slept as of the board read, not the stop: a comment made while the stop
# ran is newer than the record (H1, round 1).
rm -f "$STATE/alpha.down-at"; HT_DOWN_SLOW=2 rs_idle_stop "$RS_I" "$RS_P"
rs_at="$(awk '{print $2}' "$RS_FILE" 2>/dev/null)"; rs_down="$(cat "$STATE/alpha.down-at" 2>/dev/null)"
t review-sleep-slept-as-of-the-board-read 1 "$([ -n "$rs_at" ] && [ -n "$rs_down" ] && [[ ! "$rs_at" > "$rs_down" ]] && echo 1 || echo 0)"
# The claimed issue is the claim on the board (labelled, assigned), not only
# what the body closes: then the closing keyword, then `Refs`.
rs_idle_stop "$RS_I" "${RS_P/ - 60 green/ - - green}"
t review-sleep-the-claim-is-the-issue 60 "$(awk '{print $3}' "$RS_FILE" 2>/dev/null)"
rs_idle_stop "${RS_I/claimed/ready}" "${RS_P/ - 60 green h1 -/ - - green h1 - 77}"
t review-sleep-refs-is-the-last-fallback 77 "$(awk '{print $3}' "$RS_FILE" 2>/dev/null)"
rs_idle_stop "${RS_I/claimed/ready}" "${RS_P/ - 60 green h1 -/ - 58 green h1 - 77}"
t review-sleep-closes-before-refs 58 "$(awk '{print $3}' "$RS_FILE" 2>/dev/null)"
# A gate still pending sleeps in review only with a wait parked on that PR.
rs_idle_stop "$RS_I" "${RS_P/green/pending}"
t review-sleep-pending-without-a-wait-is-a-plain-sleep "1 0" "$(calls 'down alpha') $(rs_has)"
rs_pending_wait() { # WAIT-LINE
  echo running >"$STATE/alpha.state"; printf '0\n' >"$STATE/alpha.idle"; ht_record alpha dan-claude-bot '' 0
  rm -f "$CONF/store/wake"/alpha.* "$RS_FILE"; printf '%s\n' "$1" >"$STATE/alpha.live"
  ht_board "$RS_I" "${RS_P/green/pending}" ''
  : >"$STATE/calls"; capture tick
  printf '3\n' >"$STATE/alpha.idle"; ht_record alpha dan-claude-bot '' 3
  : >"$STATE/calls"; capture tick
  rm -f "$STATE/alpha.live"
}
rs_pending_wait $'.wait-o_r-61\to/r 61 h1 2026-10-24T10:00:00Z'
t review-sleep-pending-with-a-parked-wait-sleeps-in-review "o/r#61" "$(awk '{print $1}' "$RS_FILE" 2>/dev/null)"
rs_pending_wait $'.wait-o_r-62\to/r 62 h1 2026-10-24T10:00:00Z'
t review-sleep-a-wait-on-another-pr-is-a-plain-sleep "1 0" "$(calls 'down alpha') $(rs_has)"

# Don't-sleep rules: each still idle-stops (or not), never in review.
rs_idle_stop "$RS_I" "${RS_P/ ok ok / conflict ok }"
t review-sleep-a-conflict-is-not-in-review "1 0" "$(calls 'down alpha') $(rs_has)"
rs_idle_stop "$RS_I" "${RS_P% -} changes_requested@2026-10-24T10:30:00Z!"
t review-sleep-changes-owed-is-not-in-review "1 0" "$(calls 'down alpha') $(rs_has)"
rs_idle_stop "$RS_I" "${RS_P% -} ?"
t review-sleep-an-unread-review-column-is-not-in-review "1 0" "$(calls 'down alpha') $(rs_has)"
rs_idle_stop "${RS_I/claimed/claimed,state:needs-human}" "$RS_P"
t review-sleep-a-needs-human-claim-is-not-in-review "1 0" "$(calls 'down alpha') $(rs_has)"
# Either half on its own: the PR's issue (by its closing keyword, no claim on
# the board) carries the label, or another issue assigned to the member does.
rs_idle_stop 'I 60 2026-10-24T09:00:00Z state:needs-human -' "$RS_P"
t review-sleep-the-prs-issue-needing-a-human-is-not-in-review "1 0" "$(calls 'down alpha') $(rs_has)"
rs_idle_stop "$RS_I"$'\nI 99 2026-10-24T09:00:00Z state:needs-human dan-claude-bot' "$RS_P"
t review-sleep-another-item-needing-a-human-is-not-in-review "1 0" "$(calls 'down alpha') $(rs_has)"
# The label is the fleet's (LABEL_NEEDS_HUMAN), renamed or not.
printf 'LABEL_NEEDS_HUMAN="waits:human"\n' >>"$CONF/fleet.conf"
rs_idle_stop "${RS_I/claimed/claimed,waits:human}" "$RS_P"
t review-sleep-a-renamed-needs-human-label-is-read "1 0" "$(calls 'down alpha') $(rs_has)"
sed -i '/^LABEL_NEEDS_HUMAN="waits:human"$/d' "$CONF/fleet.conf"
rs_idle_stop "$RS_I" "${RS_P/dan-claude-bot 0 /dan-claude-bot 1 }"
t review-sleep-a-draft-is-not-in-review "1 0" "$(calls 'down alpha') $(rs_has)"
rs_idle_stop "$RS_I" "$RS_P"$'\n''P 62 2026-10-24T10:05:00Z dan-claude-bot 0 - ok ok - - green h2 -'
t review-sleep-two-prs-is-not-in-review "1 0" "$(calls 'down alpha') $(rs_has)"
# Only a builder sleeps in review: a reviewer with a PR of its own idles to
# a plain sleep.
echo running >"$STATE/beta.state"; printf '0\n' >"$STATE/beta.idle"; ht_record beta codex-bot '' 0
rm -f "$CONF/store/wake"/beta.* "$CONF/store/in-review/beta" "$STATE/beta.lock" "$STATE/beta.live"
ht_board "$RS_I" "${RS_P/dan-claude-bot 0/codex-bot 0}" ''
: >"$STATE/calls"; capture tick
printf '3\n' >"$STATE/beta.idle"; ht_record beta codex-bot '' 3
: >"$STATE/calls"; capture tick
t review-sleep-only-a-builder-sleeps-in-review "1 no" "$(calls 'down beta') $([ -e "$CONF/store/in-review/beta" ] && echo yes || echo no)"
echo stopped >"$STATE/beta.state"; ht_record beta codex-bot '' 3
# The dwell: short of IDLE_TICKS_BEFORE_STOP the box stays up.
echo running >"$STATE/alpha.state"; printf '1\n' >"$STATE/alpha.idle"; rm -f "$RS_FILE"; : >"$STATE/calls"
capture tick
t review-sleep-the-dwell-keeps-it-up "0 0" "$(calls 'down alpha') $(rs_has)"
# An operator's floor session (a human conversation) holds the box up.
rm -f "$CONF/store/wake"/alpha.*; printf '0\n' >"$STATE/alpha.idle"; ht_board "$RS_I" "$RS_P" ''
: >"$STATE/calls"; capture tick
printf '3\n' >"$STATE/alpha.idle"; : >"$STATE/alpha.operator"; : >"$STATE/calls"
capture tick
t review-sleep-an-operator-session-holds-the-box-up "0 0" "$(calls 'down alpha') $(rs_has)"
t review-sleep-the-operator-session-is-said-busy 1 "$(grep -c 'alpha: idle 3 ticks, but a duty holds its lock (busy)' <<<"$OUT")"
rm -f "$STATE/alpha.operator"

# Asleep: a label or another bare updatedAt move does not wake it...
rs_asleep
ht_board "$RS_I" "${RS_P/2026-10-24T10:00:00Z/2026-10-24T12:00:00Z}" ''
capture tick
t review-sleep-a-label-does-not-wake-it "1 0" "$(grep -c 'alpha: veto pr#o/r#61:in-review' <<<"$OUT") $(calls 'start alpha')"
# Read from two minutes before it slept: a host clock ahead of GitHub's loses
# no comment (N6).
t review-sleep-one-comments-read-a-thread "1 1" "$(grep -cxF 'comments 61 repos/o/r/issues/61/comments?since=2026-10-24T10:58:00Z&per_page=100' "$STATE/calls") $(calls 'comments 60 ')"
# ...nor findings it slept on already (the column unchanged)...
rs_asleep; printf 'o/r#61 2026-10-24T11:00:00Z 60 ok/ok/commented@2026-10-24T10:30:00Z\n' >"$RS_FILE"
ht_board "$RS_I" "${RS_P% -} commented@2026-10-24T10:30:00Z" ''
capture tick
t review-sleep-findings-it-slept-on-do-not-wake-it 0 "$(calls 'start alpha')"
# ...nor a red check outside the CI gate, nor the gate rerun (pending)...
rs_asleep; ht_board "$RS_I" "${RS_P/ ok ok / ok red }" ''
capture tick
t review-sleep-a-red-check-outside-the-gate-does-not-wake-it "1 0" "$(grep -c 'alpha: veto pr#o/r#61:in-review' <<<"$OUT") $(calls 'start alpha')"
rs_asleep; ht_board "$RS_I" "${RS_P/ green / pending }" ''
capture tick
t review-sleep-a-gate-rerun-does-not-wake-it "1 0" "$(grep -c 'alpha: veto pr#o/r#61:in-review' <<<"$OUT") $(calls 'start alpha')"
# ...nor an App's comment, a fleet login's (roster, bench, triage, its own),
# an ignored machine account's, a bot by name of unknown type, or one from
# before the sleep (or at it)...
for rs_c in 'Bot crew-engine 2026-10-24T12:00:00Z' 'User codex-bot 2026-10-24T12:00:00Z' 'User Panelist 2026-10-24T12:00:00Z' \
            'User dan-claude-bot 2026-10-24T12:00:00Z' 'User triage-bot 2026-10-24T12:00:00Z' 'User CLAassistant 2026-10-24T12:00:00Z' \
            '- claude-bot-x 2026-10-24T12:00:00Z' 'User danmt 2026-10-24T10:57:00Z' 'User danmt 2026-10-24T10:58:00Z'; do
  rs_asleep; ht_board "$RS_I" "$RS_P" ''
  # shellcheck disable=SC2086  # three words by construction
  rs_comment $rs_c; capture tick
  t "review-sleep-no-wake-for-${rs_c// /-}" 0 "$(calls 'start alpha')"
done
# ...a person's comment does: a GitHub User (a `bot` word in a person's name
# is no bot), one of unknown type without one, on the issue or on the PR.
for rs_c in 'User danmt 2026-10-24T12:00:00Z 60' 'User bot-hunter 2026-10-24T12:00:00Z 60' '- danny 2026-10-24T12:00:00Z 60' 'User danmt 2026-10-24T11:00:01Z 61' \
            'User alice 2026-10-24T10:58:01Z 61'; do
  rs_asleep; ht_board "$RS_I" "$RS_P" ''
  # shellcheck disable=SC2086  # four words by construction
  rs_comment $rs_c; capture tick
  t "review-sleep-wakes-for-${rs_c// /-}" 1 "$(grep -c 'alpha: starting why=comment#o/r#61$' <<<"$OUT")"
done
# FLEET_HUMAN always wakes, even under a login the fleet names.
printf 'FLEET_HUMAN="codex-bot"\n' >>"$CONF/fleet.conf"
rs_asleep; ht_board "$RS_I" "$RS_P" ''; rs_comment User codex-bot 2026-10-24T12:00:00Z
capture tick
t review-sleep-the-human-always-wakes-it 1 "$(grep -c 'alpha: starting why=comment#o/r#61$' <<<"$OUT")"
sed -i '/^FLEET_HUMAN="codex-bot"$/d' "$CONF/fleet.conf"
# Who may direct the work (N3): the repo's owner, org members and collaborators (OWNER, MEMBER, COLLABORATOR)
# wakes it; anyone else's comment does not, and buys no session — FLEET_HUMAN
# (danmt, examples/fleet.conf) whatever GitHub says of it.
for rs_a in OWNER MEMBER COLLABORATOR; do
  rs_asleep; ht_board "$RS_I" "$RS_P" ''; rs_comment User alice 2026-10-24T12:00:00Z 61 "$rs_a"
  capture tick
  t "review-sleep-wakes-for-an-${rs_a,,}" 1 "$(grep -c 'alpha: starting why=comment#o/r#61$' <<<"$OUT")"
done
for rs_a in CONTRIBUTOR FIRST_TIME_CONTRIBUTOR FIRST_TIMER NONE MANNEQUIN -; do
  rs_asleep; ht_board "$RS_I" "$RS_P" ''; rs_comment User alice 2026-10-24T12:00:00Z 61 "$rs_a"; rs_comment - bob 2026-10-24T12:00:00Z 60 "$rs_a"
  capture tick
  t "review-sleep-no-wake-for-a-${rs_a,,}" 0 "$(calls 'start alpha')"
done
rs_asleep; ht_board "$RS_I" "$RS_P" ''; rs_comment User danmt 2026-10-24T12:00:00Z 61 NONE
capture tick
t review-sleep-the-human-wakes-it-whatever-its-standing 1 "$(grep -c 'alpha: starting why=comment#o/r#61$' <<<"$OUT")"
# The triage login is the fleet's, roster member or not (FLEET_TRIAGE).
printf 'FLEET_TRIAGE="triage-app"\n' >>"$CONF/fleet.conf"
rs_asleep; ht_board "$RS_I" "$RS_P" ''; rs_comment User triage-app 2026-10-24T12:00:00Z
capture tick
t review-sleep-no-wake-for-the-triage-login 0 "$(calls 'start alpha')"
sed -i '/^FLEET_TRIAGE="triage-app"$/d' "$CONF/fleet.conf"
# An issue thread that cannot be read (a number that is a PR, an issue
# deleted or moved) mutes neither the PR's thread nor what it did return.
rs_asleep; ht_board "$RS_I" "$RS_P" ''; : >"$STATE/board.comments-rc.60"; rs_comment User danmt 2026-10-24T12:00:00Z 61
capture tick
t review-sleep-an-unreadable-issue-thread-mutes-nothing 1 "$(grep -c 'alpha: starting why=comment#o/r#61$' <<<"$OUT")"
rs_asleep; ht_board "$RS_I" "$RS_P" ''; : >"$STATE/board.comments-rc.60"; rs_comment User danmt 2026-10-24T12:00:00Z 60
capture tick
t review-sleep-a-half-read-thread-still-counts 1 "$(grep -c 'alpha: starting why=comment#o/r#61$' <<<"$OUT")"
# A read that failed is said, once a tick for the sleeper (N5): the board's
# reads are (#876).
t review-sleep-a-failed-comment-read-is-said 1 "$(grep -c '^  alpha: the comment read of o/r failed (#60: gh gave no reason)' <<<"$OUT")"
rs_asleep; ht_board "$RS_I" "$RS_P" ''; : >"$STATE/board.comments-rc.60"; : >"$STATE/board.comments-rc.61"
capture tick
t review-sleep-two-failed-reads-are-one-line "1 0" "$(grep -c 'alpha: the comment read of o/r failed (#61: gh gave no reason; #60: gh gave no reason)' <<<"$OUT") $(calls 'start alpha')"
rs_asleep; ht_board "$RS_I" "$RS_P" ''; rs_comment User danmt 2026-10-24T12:00:00Z
capture tick
# Woken, the record goes and the dwell restarts: it is not stopped next tick.
printf '3\n' >"$STATE/alpha.idle"; : >"$STATE/calls"
capture tick
t review-sleep-a-woken-sleeper-restarts-its-dwell "1 0 0" "$(calls 'idle-reset alpha') $(calls 'down alpha') $(rs_has)"
# ...under the duty's lock (L2): a duty tick between its read and write of the
# count would put N+1 back over it.
t review-sleep-the-reset-is-under-the-duty-lock 1 "$(calls 'idle-reset-locked alpha')"
# A reset that does not land keeps the record, and is tried again.
rs_asleep; echo running >"$STATE/alpha.state"; : >"$STATE/alpha.reset-fail"; printf '0\n' >"$STATE/alpha.idle"
capture tick
t review-sleep-a-failed-reset-keeps-the-record "1 1" "$(calls 'idle-reset alpha') $(rs_has)"
rm -f "$STATE/alpha.reset-fail"; : >"$STATE/calls"; capture tick
t review-sleep-the-reset-is-tried-again "1 0" "$(calls 'idle-reset alpha') $(rs_has)"
# A dry run resets nothing and keeps the record.
rs_asleep; echo running >"$STATE/alpha.state"; printf '0\n' >"$STATE/alpha.idle"
capture tick --dry-run
t review-sleep-a-dry-run-resets-nothing "0 1" "$(calls 'idle-reset alpha') $(rs_has)"
# A review posted wakes it: changes requested by the context, findings
# (COMMENTED) as a person speaking too, so the resume session answers them.
rs_asleep; ht_board "$RS_I" "${RS_P% -} commented@2026-10-24T12:00:00Z" ''
capture tick
t review-sleep-a-review-with-findings-wakes-it 1 "$(grep -c 'alpha: starting why=comment#o/r#61,pr#o/r#61$' <<<"$OUT")"
rs_asleep; ht_board "$RS_I" "${RS_P% -} changes_requested@2026-10-24T12:00:00Z!" ''
capture tick
t review-sleep-changes-requested-wakes-it 1 "$(grep -c 'alpha: starting why=pr#o/r#61$' <<<"$OUT")"
# CI red and a conflict wake it, by the context.
rs_asleep; ht_board "$RS_I" "${RS_P/ green / red }" ''
capture tick
t review-sleep-ci-red-wakes-it 1 "$(grep -c 'alpha: starting why=pr#o/r#61$' <<<"$OUT")"
rs_asleep; ht_board "$RS_I" "${RS_P/ ok ok / conflict ok }" ''
capture tick
t review-sleep-a-conflict-wakes-it 1 "$(grep -c 'alpha: starting why=pr#o/r#61$' <<<"$OUT")"
# Merged or closed: off the open list, it wakes with no ready issue at all.
rs_asleep; ht_board "$RS_I" '' ''
capture tick
t review-sleep-a-merge-wakes-it 1 "$(grep -c 'alpha: starting why=closed#o/r#61$' <<<"$OUT")"
rs_asleep; ht_board "$RS_I" '' ''
capture tick --dry-run
t review-sleep-a-dry-run-writes-no-closed-record "o/r#61 2026-10-24T11:00:00Z 60 $RS_CTX" "$(cat "$RS_FILE" 2>/dev/null)"
rs_asleep; ht_board "$RS_I" '' ''
capture tick
# The merge is kept in the record (L1): the floor drops IN REVIEW at once,
# and `closed#` goes on, its board read or not, until the box runs.
t review-sleep-a-merge-is-kept-in-the-record "o/r#61 2026-10-24T11:00:00Z 60 closed" "$(cat "$RS_FILE" 2>/dev/null)"
echo stopped >"$STATE/alpha.state"; rm -f "$CONF/store/wake"/alpha.* "$STATE/board.prs"; : >"$STATE/calls"
capture tick
t review-sleep-a-merge-seen-still-wakes-it 1 "$(grep -c 'alpha: starting why=closed#o/r#61$' <<<"$OUT")"
# A board whose PR read failed says nothing: never a merge (V02).
rs_asleep; rm -f "$STATE/board.prs"; printf '%s\n' "$RS_I" >"$STATE/board.issues"
capture tick
t review-sleep-an-unread-board-is-no-merge "0 0" "$(grep -c 'closed#o/r#61' <<<"$OUT") $(calls 'start alpha')"
# A read cut at WAKE_PR_LIMIT may have left it out: its PR is read directly —
# open and unmoved is nothing, a person's comment still wakes it, a merge or
# a moved context too. Unreadable, nothing is assumed.
rs_direct() { # STATE [CONCLUSION] [MERGEABLE] [HOUSEKEEPING-CONCLUSION] [REVIEWS-JSON] [REQUESTED-LOGINS-JSON] [LABELS-CONF]
  jq -cn --arg s "$1" --arg c "${2:-SUCCESS}" --arg m "${3:-MERGEABLE}" --arg hk "${4:-}" --argjson rv "${5:-[]}" --argjson rq "${6:-[]}" --arg conf "${7:-}" '{data:{repository:{object:(if $conf == "" then null else {text:$conf} end),pullRequest:{number:61,state:$s,
    updatedAt:"2026-10-24T10:00:00Z",isDraft:false,mergeable:$m,author:{login:"dan-claude-bot"},headRefOid:"h1",
    reviews:{nodes:$rv},latestOpinionatedReviews:{nodes:[]},
    reviewRequests:{nodes:[$rq[] | {requestedReviewer:{__typename:"User",login:.}}]},
    commits:{nodes:[{commit:{statusCheckRollup:{contexts:{nodes:([{__typename:"CheckRun",name:"ci-shell",status:"COMPLETED",
      conclusion:$c,startedAt:"2026-10-24T09:00:00Z",checkSuite:{workflowRun:{workflow:{name:"ci"}}}}]
      + (if $hk == "" then [] else [{__typename:"CheckRun",name:"labels",status:"COMPLETED",conclusion:$hk,
          startedAt:"2026-10-24T09:30:00Z",checkSuite:{workflowRun:{workflow:{name:"housekeeping"}}}}] end))}}}}]}}}}}' >"$STATE/board.direct"
}
RS_OTHER='P 70 2026-10-24T10:00:00Z someone 0 - ok ok - - green h7 -'
rs_asleep; ht_board "$RS_I" "$RS_OTHER" ''
WAKE_PR_LIMIT=1 capture tick
t review-sleep-a-truncated-board-unread-is-no-merge "0 1" "$(grep -c 'closed#o/r#61' <<<"$OUT") $(calls 'direct ')"
rs_asleep; ht_board "$RS_I" "$RS_OTHER" ''; rs_direct OPEN
WAKE_PR_LIMIT=1 capture tick
t review-sleep-a-truncated-board-reads-its-pr "0 1" "$(calls 'start alpha') $(calls 'direct ')"
rs_asleep; ht_board "$RS_I" "$RS_OTHER" ''; rs_direct OPEN; rs_comment User danmt 2026-10-24T12:00:00Z
WAKE_PR_LIMIT=1 capture tick
t review-sleep-a-truncated-board-sees-a-comment 1 "$(grep -c 'alpha: starting why=comment#o/r#61$' <<<"$OUT")"
rs_asleep; ht_board "$RS_I" "$RS_OTHER" ''; rs_direct MERGED
WAKE_PR_LIMIT=1 capture tick
t review-sleep-a-truncated-board-sees-a-merge 1 "$(grep -c 'alpha: starting why=closed#o/r#61$' <<<"$OUT")"
rs_asleep; ht_board "$RS_I" "$RS_OTHER" ''; rs_direct OPEN FAILURE
WAKE_PR_LIMIT=1 capture tick
t review-sleep-a-truncated-board-sees-ci-red 1 "$(grep -c 'alpha: starting why=pr#o/r#61$' <<<"$OUT")"
# The column there is judged with the PR's open requests (X22): a panel's
# findings hold while its round is partial, as on the board, and wake it
# once the round is whole.
RS_PRV="[$(ht1061_r COMMENTED panelist 2026-10-24T12:00:00Z User NONE)]"
rs_asleep; ht_board "$RS_I" "$RS_OTHER" ''; rs_direct OPEN SUCCESS MERGEABLE '' "$RS_PRV" '["panelist"]'
WAKE_PR_LIMIT=1 capture tick
t review-sleep-a-truncated-board-holds-a-partial-round "0 1" "$(calls 'start alpha') $(calls 'direct ')"
rs_asleep; ht_board "$RS_I" "$RS_OTHER" ''; rs_direct OPEN SUCCESS MERGEABLE '' "$RS_PRV"
WAKE_PR_LIMIT=1 capture tick
t review-sleep-a-truncated-board-wakes-for-a-whole-round 1 "$(grep -c 'alpha: starting why=comment#o/r#61' <<<"$OUT")"
# The panel is the fleet's bench (FLEET_BENCH, read each tick): a request left
# open to another fleet login (codex-bot, a roster member off the bench)
# holds nothing.
rs_asleep; ht_board "$RS_I" "$RS_OTHER" ''; rs_direct OPEN SUCCESS MERGEABLE '' "$RS_PRV" '["codex-bot"]'
WAKE_PR_LIMIT=1 capture tick
t review-sleep-an-off-bench-request-holds-nothing 1 "$(grep -c 'alpha: starting why=comment#o/r#61' <<<"$OUT")"
# With no bench, the panel there is the repository's labels.conf, read in the
# same query (Z06): a request open to a fleet login off its `panel=` line
# holds nothing, as on the board.
sed -i '/^FLEET_BENCH="panelist"$/d' "$CONF/fleet.conf"
rs_asleep; ht_board "$RS_I" "$RS_OTHER" ''
rs_direct OPEN SUCCESS MERGEABLE '' "[$(ht1061_r COMMENTED triage-bot 2026-10-24T12:00:00Z User NONE)]" '["codex-bot"]' 'panel=triage-bot'
WAKE_PR_LIMIT=1 capture tick
t review-sleep-a-truncated-board-reads-the-repos-panel 1 "$(grep -c 'alpha: starting why=comment#o/r#61' <<<"$OUT")"
printf 'FLEET_BENCH="panelist"\n' >>"$CONF/fleet.conf"
# Housekeeping is outside the gate there too, as on the board (V17).
rs_asleep; ht_board "$RS_I" "$RS_OTHER" ''; rs_direct OPEN SUCCESS MERGEABLE FAILURE
WAKE_PR_LIMIT=1 capture tick
t review-sleep-a-truncated-board-housekeeping-red-is-nothing "0 1" "$(calls 'start alpha') $(calls 'direct ')"
# The board's GraphQL asks for at most 100 PRs, GitHub's cap, whatever
# WAKE_PR_LIMIT says: past it the whole read fails (EXCESSIVE_PAGINATION).
rs_asleep; ht_board "$RS_I" "$RS_P" ''
WAKE_PR_LIMIT=150 capture tick
t review-sleep-graphql-first-is-capped-at-100 "1 0" "$(grep -c '^graphql .* first=100 ' "$STATE/calls") $(grep -c 'first=150' "$STATE/calls")"
# A needs-human label on the claim while asleep: a plain sleep, no wake, even
# with a person's comment (it waits on that person, not on the review).
rs_asleep; ht_board "${RS_I/claimed/claimed,state:needs-human}" "$RS_P" ''
capture tick
t review-sleep-needs-human-while-asleep-ends-the-review-sleep "0 0" "$(calls 'start alpha') $(rs_has)"
rs_asleep; ht_board "${RS_I/claimed/claimed,state:needs-human}" "$RS_P" ''; rs_comment User danmt 2026-10-24T12:00:00Z
capture tick
t review-sleep-needs-human-reads-no-comment "0 0" "$(calls 'start alpha') $(calls 'comments ')"
# A record for a repository the fleet no longer has goes (#1014).
rs_asleep 'x/gone#61'; ht_board "$RS_I" "$RS_P" ''
capture tick
t review-sleep-a-repository-gone-takes-the-record 0 "$(rs_has)"
# When it last worked (N1, O1, O2): `in-review-seen` holds `since` and
# `quiet` (wake_review_seen; the state table is in the PR body). A tick that
# sees it asleep in review stamps both with its board read (a dry run stamps
# nothing); the next sleep is read from `since`.
RS_SEEN="$CONF/store/in-review-seen/alpha"
rs_asleep; ht_board "$RS_I" "$RS_P" ''; rm -f "$RS_SEEN"; capture tick --dry-run
t review-sleep-a-dry-run-stamps-nothing 0 "$([ -e "$RS_SEEN" ] && echo 1 || echo 0)"
rs_before="$(date -u +%Y-%m-%dT%H:%M:%SZ)"; capture tick
t review-sleep-stopped-is-stamped 2 "$(grep -cE '^[0-9-]{10}T[0-9:]{8}Z$' "$RS_SEEN" 2>/dev/null)"
t review-sleep-the-stamp-is-this-ticks 1 "$([[ ! "$(head -1 "$RS_SEEN" 2>/dev/null)" < "$rs_before" ]] && echo 1 || echo 0)"
rs_woke_at() { date -u -d "$1 sec ago" +%Y-%m-%dT%H:%M:%SZ; }
rs_seen() { printf '%s\n' "$@" >"$RS_SEEN"; } # SINCE [QUIET]
# A box stopped any other way — a plain sleep, `crew stop`, a drain — is not
# stamped (R2): the count it stopped with may be a 0 its last session wrote,
# and a quiet read now would then carry `since` past that session's read. So
# too a record whose box stopped at a 0 (started, worked, stopped between two
# ticks).
rm -f "$RS_FILE"; rs_seen 2026-10-24T09:00:00Z 2026-10-24T10:00:00Z; capture tick
t review-sleep-a-plain-stopped-box-is-not-stamped "2026-10-24T09:00:00Z 2026-10-24T10:00:00Z" "$(paste -sd' ' "$RS_SEEN")"
rs_asleep; ht_record alpha dan-claude-bot '' 0; rs_seen 2026-10-24T09:00:00Z 2026-10-24T10:00:00Z; capture tick
t review-sleep-stopped-at-a-0-is-not-stamped "2026-10-24T09:00:00Z 2026-10-24T10:00:00Z" "$(paste -sd' ' "$RS_SEEN")"
rm -f "$RS_FILE"
rs_since() { awk '{print $2}' "$RS_FILE" 2>/dev/null; }
# rs_tick STATE [IDLE] — one tick of alpha on the board as it stands: a
# running box has seen it already (it idles), a stopped one reads it anew.
rs_tick() {
  echo "$1" >"$STATE/alpha.state"; printf '%s\n' "${2:-3}" >"$STATE/alpha.idle"; ht_record alpha dan-claude-bot '' "${2:-3}"
  [ "$1" = running ] || rm -f "$CONF/store/wake"/alpha.*
  : >"$STATE/calls"; capture tick
}
# Only the states it reads: a `box info` that failed (`?`) or a frozen box, a
# running box whose idle count did not answer, a dry run, a member that is
# no builder — none is stamped.
for rs_s in '?' frozen; do
  rs_seen 2026-10-24T09:00:00Z 2026-10-24T09:00:00Z; rs_tick "$rs_s"
  t "review-sleep-${rs_s/\?/unknown}-is-not-stamped" "2026-10-24T09:00:00Z 2026-10-24T09:00:00Z" "$(paste -sd' ' "$RS_SEEN")"
done
rs_seen 2026-10-24T09:00:00Z 2026-10-24T10:00:00Z; : >"$STATE/alpha.idle-fail"; rs_tick running 3; rm -f "$STATE/alpha.idle-fail"
t review-sleep-an-unread-idle-count-is-not-stamped "2026-10-24T09:00:00Z 2026-10-24T10:00:00Z" "$(paste -sd' ' "$RS_SEEN")"
# ...nor one whose answer was cut after the count: no `free` line is no free
# read (G4).
: >"$STATE/alpha.idle-cut"; rs_tick running 1; rm -f "$STATE/alpha.idle-cut"
t review-sleep-a-cut-answer-is-not-stamped "2026-10-24T09:00:00Z 2026-10-24T10:00:00Z" "$(paste -sd' ' "$RS_SEEN")"
# ...nor a count too long to be one: 2^64 wraps to 0 in the shell's
# arithmetic, and would read as a session's 0.
t review-sleep-an-overlong-count-is-not-stamped "2026-10-24T09:00:00Z 2026-10-24T10:00:00Z" "$(
  CONFIG_DIR="$TMP/rs-big"; TICK_BOARD_AT=2026-10-24T12:00:00Z; mkdir -p "$CONFIG_DIR/store/in-review-seen"
  printf '2026-10-24T09:00:00Z\n2026-10-24T10:00:00Z\n' >"$CONFIG_DIR/store/in-review-seen/alpha"
  wake_review_seen alpha running 18446744073709551616 free 0 builder; paste -sd' ' "$CONFIG_DIR/store/in-review-seen/alpha")"
# A plain 0 read with no `quiet` keeps a known `since` (R3; mutant X03 set
# it to EVER: every director comment ever made, once more).
t review-sleep-a-0-without-quiet-keeps-a-known-since "2026-10-24T09:00:00Z" "$(
  CONFIG_DIR="$TMP/rs-noquiet"; TICK_BOARD_AT=2026-10-24T12:00:00Z; mkdir -p "$CONFIG_DIR/store/in-review-seen"
  printf '2026-10-24T09:00:00Z\n' >"$CONFIG_DIR/store/in-review-seen/alpha"
  wake_review_seen alpha running 0 free 0 builder; paste -sd' ' "$CONFIG_DIR/store/in-review-seen/alpha" | sed 's/ $//')"
rs_seen 2026-10-24T09:00:00Z 2026-10-24T09:00:00Z; echo running >"$STATE/alpha.state"; printf '1\n' >"$STATE/alpha.idle"; capture tick --dry-run
t review-sleep-a-dry-run-running-is-not-stamped "2026-10-24T09:00:00Z 2026-10-24T09:00:00Z" "$(paste -sd' ' "$RS_SEEN")"
echo stopped >"$STATE/alpha.state"
t review-sleep-only-a-builder-is-stamped 0 "$([ -e "$CONF/store/in-review-seen/beta" ] || [ -e "$CONF/store/in-review-seen/gamma" ] && echo 1 || echo 0)"
# A person's reply made while the box was awake — after it last worked, in
# its idle dwell — is answered: its next sleep reads from when it woke, not
# from the stop, so the reply wakes it (the reviewer's probe PA). One made
# before it woke (past the clock slack) is not read.
rs_dwell_sleep() { # COMMENT-SECONDS-AGO — woke 15 min ago, stopped, a person's comment then
  rs_seen "$(rs_woke_at 900)" "$(rs_woke_at 900)"
  rs_idle_stop "$RS_I" "$RS_P"
  echo stopped >"$STATE/alpha.state"; ht_record alpha dan-claude-bot '' 3
  rm -f "$CONF/store/wake"/alpha.* "$STATE"/board.comments*; : >"$STATE/calls"
  ht_board "$RS_I" "${RS_P/2026-10-24T10:00:00Z/$(rs_woke_at 1)}" ''
  rs_comment User alice "$(rs_woke_at "$1")" 61
  capture tick
}
rs_dwell_sleep 300
t review-sleep-its-since-is-when-it-woke 1 "$([ "$(rs_since)" \< "$(rs_woke_at 600)" ] && echo 1 || echo 0)"
t review-sleep-a-comment-made-in-the-dwell-wakes-it 1 "$(grep -c 'alpha: starting why=comment#o/r#61$' <<<"$OUT")"
rs_dwell_sleep 1200
t review-sleep-a-comment-from-before-it-woke-does-not 0 "$(calls 'start alpha')"
# The whole cycle (round 3's RV1): asleep, a collaborator's Q1 wakes it, the
# woken tick's reset and the session it bought, the dwell, the stop; Q2, made
# after it woke (in the dwell), wakes it again; with no Q2 nothing does.
rs_cycle() { # dwell | none [SEEN-STAMP, else none]
  rm -f "$RS_SEEN"; [ -z "${2:-}" ] || rs_seen "$2" "$2"; rs_asleep; ht_board "$RS_I" "$RS_P" ''
  rs_comment User alice "$(rs_woke_at 600)" 61
  capture tick
  RS_W1="$(grep -c 'alpha: starting why=comment#o/r#61$' <<<"$OUT")"; RS_SEEN1="$(head -1 "$RS_SEEN" 2>/dev/null)"
  echo running >"$STATE/alpha.state"; printf '3\n' >"$STATE/alpha.idle"; ht_record alpha dan-claude-bot '' 0
  rm -f "$CONF/store/wake"/alpha.*; : >"$STATE/calls"; capture tick
  sleep 1
  [ "$1" != dwell ] || rs_comment User alice "$(rs_woke_at 0)" 61
  rs_tick running 1; rs_tick running 3
  RS_DOWN="$(calls 'down alpha')"; RS_SINCE="$(rs_since)"
  rs_tick stopped
}
rs_cycle dwell
t review-sleep-cycle-q1-wakes-it 1 "$RS_W1"
t review-sleep-cycle-it-sleeps-in-review-again "1 $RS_SEEN1" "$RS_DOWN $RS_SINCE"
t review-sleep-cycle-a-reply-in-the-dwell-wakes-it 1 "$(grep -c 'alpha: starting why=comment#o/r#61$' <<<"$OUT")"
rs_cycle none
t review-sleep-cycle-no-reply-no-wake 0 "$(calls 'start alpha')"
# ...and so from a stamp older than Q1 (Z24): the tick that wakes it stamps
# both lines, so the woken tick's `since` is the wake, never the old quiet.
rs_cycle none "$(rs_woke_at 1200)"
t review-sleep-cycle-an-old-stamp-no-reply-no-wake 0 "$(calls 'start alpha')"
# A reply made while the session Q1 bought still works (F1, the reviewer's
# RV8): it holds the duty's lock, so its reset fails and the box's count is
# still the one it slept with. That read moves neither stamp; the session
# acts and ends, the box dwells and sleeps from the wake: the reply wakes it.
rm -f "$RS_SEEN"; rs_asleep; ht_board "$RS_I" "$RS_P" ''
rs_comment User alice "$(rs_woke_at 1200)" 61
capture tick
RS_W1="$(grep -c 'alpha: starting why=comment#o/r#61$' <<<"$OUT")"
RS_T1="$(rs_woke_at 900)"; rs_seen "$RS_T1" "$RS_T1"; rs_comment User alice "$(rs_woke_at 600)" 61
printf 'held 40\n' >"$STATE/alpha.lock"; : >"$STATE/alpha.reset-fail"
rm -f "$CONF/store/wake"/alpha.*; rs_tick running 3
RS_SEEN2="$(paste -sd' ' "$RS_SEEN")"
rm -f "$STATE/alpha.reset-fail"; : >"$STATE/alpha.lock"
rs_tick running 0; rs_tick running 1; rs_tick running 3
RS_DOWN="$(calls 'down alpha')"; RS_SINCE="$(rs_since)"
rs_tick stopped
t review-sleep-a-busy-read-moves-no-stamp "1 $RS_T1 $RS_T1" "$RS_W1 $RS_SEEN2"
t review-sleep-a-reply-during-the-woken-session-wakes-it "1 1" "$RS_DOWN $(grep -c 'alpha: starting why=comment#o/r#61$' <<<"$OUT")"
# An operator's session from the floor (G1, the reviewer's RV12) runs outside
# the duty's lock: the read finds its marker and is busy, so no stamp moves
# while it works, and a comment made during it is after `since` even when a
# duty session's 0 follows.
RS_T1="$(rs_woke_at 900)"; rs_seen "$RS_T1" "$RS_T1"; ht_board "$RS_I" "$RS_P" ''; rm -f "$RS_FILE" "$STATE"/board.comments*
: >"$STATE/alpha.operator"; rs_comment User alice "$(rs_woke_at 600)" 61
rs_tick running 1; rs_tick running 2; RS_SEEN2="$(paste -sd' ' "$RS_SEEN")"
rm -f "$STATE/alpha.operator"
rs_tick running 0; rs_tick running 1; rs_tick running 3
RS_DOWN="$(calls 'down alpha')"; rs_tick stopped
t review-sleep-an-operator-session-moves-no-stamp "$RS_T1 $RS_T1" "$RS_SEEN2"
t review-sleep-a-comment-during-an-operator-session-wakes-it "1 1" "$RS_DOWN $(grep -c 'alpha: starting why=comment#o/r#61$' <<<"$OUT")"
# A 0 no duty session wrote moves nothing (rows 6 and 7): the operator's
# session ends with `0 operator` (a conversation is no read of the thread),
# the woken sleeper's reset with `0 woken`. Read as a session's 0, either
# would carry `since` to a quiet read after a comment no session read.
RS_T1="$(rs_woke_at 1500)"; rs_seen "$RS_T1" "$(rs_woke_at 300)"; ht_board "$RS_I" "$RS_P" ''; rm -f "$RS_FILE" "$STATE"/board.comments*
rs_comment User alice "$(rs_woke_at 600)" 61
rs_tick running '0 operator'; RS_SEEN2="$(head -1 "$RS_SEEN")"; rs_tick running 1; rs_tick running 3
RS_DOWN="$(calls 'down alpha')"; rs_tick stopped
t review-sleep-an-operators-0-moves-nothing "$RS_T1 1 1" "$RS_SEEN2 $RS_DOWN $(grep -c 'alpha: starting why=comment#o/r#61$' <<<"$OUT")"
RS_T1="$(rs_woke_at 1200)"; rs_asleep; ht_board "$RS_I" "$RS_P" ''; rs_seen "$RS_T1" "$(rs_woke_at 900)"
rs_comment User alice "$(rs_woke_at 1050)" 61
echo running >"$STATE/alpha.state"; printf '3\n' >"$STATE/alpha.idle"; : >"$STATE/calls"; capture tick
RS_SEEN2="$(head -1 "$RS_SEEN")"; RS_RESET="$(calls 'idle-reset alpha') $(rs_has)"
rs_tick running 1; rs_tick running 3; RS_DOWN="$(calls 'down alpha')"; rs_tick stopped
t review-sleep-the-reset-0-moves-nothing "1 0 $RS_T1 1 1" "$RS_RESET $RS_SEEN2 $RS_DOWN $(grep -c 'alpha: starting why=comment#o/r#61$' <<<"$OUT")"
# The box's own no-op duty tick holds the lock on the host's grid (G2, the
# reviewer's RV11): a busy read of a session's plain 0 still sets `since` to
# the quiet read before it (that session began after it), so a build whose
# one 0 collided with it does not wake for a comment it read.
ht_board "$RS_I" "$RS_P" ''; rm -f "$RS_FILE" "$STATE"/board.comments*
rs_comment User alice "$(rs_woke_at 172800)" 60; rs_seen "$(rs_woke_at 259200)" "$(rs_woke_at 259200)"
rs_tick running 1; printf 'held 40\n' >"$STATE/alpha.lock"; rs_tick running 0; : >"$STATE/alpha.lock"
rs_tick running 1; rs_tick running 3; RS_SINCE="$(rs_since)"; rs_tick stopped
t review-sleep-a-busy-read-of-a-0-moves-since "0 1" "$(calls 'start alpha') $([ "$RS_SINCE" \> "$(rs_woke_at 3600)" ] && echo 1 || echo 0)"
# ...but a busy read of N>0 moves nothing, and that box is not stopped under
# the run or the operator's session (G4).
for rs_b in lock operator; do
  rs_seen 2026-10-24T09:00:00Z 2026-10-24T10:00:00Z; ht_board "$RS_I" "$RS_P" ''; rm -f "$RS_FILE"
  if [ "$rs_b" = lock ]; then printf 'held 40\n' >"$STATE/alpha.lock"; else : >"$STATE/alpha.operator"; fi
  rs_tick running 3
  t "review-sleep-busy-by-$rs_b-is-not-stopped-mid-session" "1 0 2026-10-24T09:00:00Z 2026-10-24T10:00:00Z" \
    "$(grep -c 'alpha: idle 3 ticks, but a duty holds its lock (busy) — not stopped mid-session' <<<"$OUT") $(calls 'down alpha') $(paste -sd' ' "$RS_SEEN")"
  : >"$STATE/alpha.lock"; rm -f "$STATE/alpha.operator"
done
# A long build (O1, round 3's RV3): seen stopped 3 days ago, it worked for
# days; a collaborator's comment 2 days ago was read by the build's sessions.
# The sleep after it reads from the last read that saw it idle before its
# last session: that comment wakes nothing; one after it, in the dwell, does.
rs_build() { # IDLE-COUNTS SEEN-FILE-LINES... — the build's ticks, then the stop and a stopped tick
  local i; ht_board "$RS_I" "$RS_P" ''; rm -f "$RS_FILE" "$STATE"/board.comments*
  rs_comment User alice "$(rs_woke_at 172800)" 60
  i="$1"; shift; rs_seen "$@"
  for i in $i; do rs_tick running "$i"; done
  RS_SINCE="$(rs_since)"; rs_tick stopped
}
rs_build '1 0 3' "$(rs_woke_at 259200)" "$(rs_woke_at 259200)"
t review-sleep-a-comment-the-build-read-wakes-nothing "0 1" "$(calls 'start alpha') $([ "$RS_SINCE" \> "$(rs_woke_at 3600)" ] && echo 1 || echo 0)"
# A stamp with no `quiet` line, or none worth reading, keeps `since` at a 0:
# when the session that acted began is not known, and a read's own time
# could be after it (row 17). Its cost is that comment, once more.
rs_build '0 3' "$(rs_woke_at 259200)"
t review-sleep-a-stamp-without-quiet-keeps-since 1 "$(calls 'start alpha')"
# A reply made after the last quiet read — to an answer the session that
# began after it gave — is after `since`, though the host saw the session's
# work only later: it wakes it.
rs_seen "$(rs_woke_at 900)" "$(rs_woke_at 600)"; ht_board "$RS_I" "$RS_P" ''; rm -f "$RS_FILE" "$STATE"/board.comments*
rs_comment User alice "$(rs_woke_at 300)" 61
rs_tick running 0; rs_tick running 3; RS_SINCE="$(rs_since)"; rs_tick stopped
t review-sleep-a-reply-after-the-quiet-read-wakes-it "1 1" "$([ "$RS_SINCE" \< "$(rs_woke_at 500)" ] && echo 1 || echo 0) $(grep -c 'alpha: starting why=comment#o/r#61$' <<<"$OUT")"
# ...and so across back-to-back sessions (Z12): a read that saw it acted is
# no quiet read, so a second one keeps `since` before the reply.
rs_seen "$(rs_woke_at 900)" "$(rs_woke_at 900)"; ht_board "$RS_I" "$RS_P" ''; rm -f "$RS_FILE" "$STATE"/board.comments*
rs_comment User alice "$(rs_woke_at 600)" 61
rs_tick running 0; rs_tick running 0; rs_tick running 3; rs_tick stopped
t review-sleep-back-to-back-sessions-keep-the-quiet-read 1 "$(grep -c 'alpha: starting why=comment#o/r#61$' <<<"$OUT")"
# A director comments as the claim takes needs-human (H1, the reviewer's
# N1): that tick drops the record without a wake, and stamps nothing (the
# stamp comes after the filter), so once the label lifts and it sleeps in
# review again, the comment is still owed.
RS_T1="$(rs_woke_at 3600)"; rs_seen "$RS_T1" "$RS_T1"; rs_asleep; ht_board "${RS_I/claimed/claimed,state:needs-human}" "$RS_P" ''
rs_comment User alice "$(rs_woke_at 600)" 61
capture tick
RS_N1="$(calls 'start alpha') $(rs_has) $(paste -sd' ' "$RS_SEEN")"
ht_board "$RS_I" "$RS_P" ''; rs_tick running 1; rs_tick running 3; RS_DOWN="$(calls 'down alpha')"; rs_tick stopped
t review-sleep-a-comment-as-needs-human-lands-is-still-owed "0 0 $RS_T1 $RS_T1 1 1" "$RS_N1 $RS_DOWN $(grep -c 'alpha: starting why=comment#o/r#61$' <<<"$OUT")"
# A box never stamped (hire, running across the upgrade, O2) reads every
# comment (WAKE_REVIEW_EVER): what it read before the host first saw it is
# not known, and a read's own time could be after a comment it never read.
# So a reply in its dwell (5 min before the stop, past the slack) is
# answered; the cost is one wake for an old comment, once.
rm -f "$RS_SEEN"; rs_idle_stop "$RS_I" "$RS_P"
t review-sleep-never-stamped-reads-every-comment "$WAKE_REVIEW_EVER" "$(rs_since)"
rm -f "$RS_SEEN"; ht_board "$RS_I" "$RS_P" ''; rm -f "$RS_FILE" "$STATE"/board.comments*
rs_tick running 0; rs_comment User alice "$(rs_woke_at 300)" 61
t review-sleep-no-stamp-yet-is-said-nowhere 0 "$(grep -c 'in-review-seen' <<<"$OUT")"
rs_tick running 3
rs_tick stopped
t review-sleep-never-seen-stopped-a-dwell-reply-wakes-it 1 "$(grep -c 'alpha: starting why=comment#o/r#61$' <<<"$OUT")"
rm -f "$RS_SEEN"; ht_board "$RS_I" "$RS_P" ''; rm -f "$RS_FILE" "$STATE"/board.comments*
rs_before="$(date -u +%Y-%m-%dT%H:%M:%SZ)"; rs_tick running 1
t review-sleep-first-seen-idle-is-stamped "$WAKE_REVIEW_EVER 1" "$(head -1 "$RS_SEEN" 2>/dev/null) $([[ ! "$(sed -n 2p "$RS_SEEN" 2>/dev/null)" < "$rs_before" ]] && echo 1 || echo 0)"
# A stamp that is no board read — torn, garbled, in the future (a clock set
# back) — is none (X05): read as no stamp at all, every comment.
for rs_g in garbage 2026-99-99T00:00:00Z 2099-01-01T00:00:00Z; do
  rs_seen "$rs_g" "$rs_g"; ht_board "$RS_I" "$RS_P" ''; rm -f "$RS_FILE"
  rs_tick running 0; rs_tick running 3
  t "review-sleep-a-stamp-${rs_g}-is-none" "$WAKE_REVIEW_EVER" "$(rs_since)"
done
# ...and a time `date` reads that is no board read is none either: `since`
# rides in the comment read's query string.
t review-sleep-a-stamp-is-a-board-read "0 1 1 1 1 1 1" "$(for v in 2026-10-24T09:00:00Z garbage 2026-13-01T00:00:00Z 2099-01-01T00:00:00Z '' yesterday '2026-10-24 09:00'; do wake_review_stamp_ok "$v"; printf '%s ' "$?"; done | sed 's/ $//')"
t review-sleep-the-note-reads-no-garbled-stamp "$WAKE_REVIEW_EVER" "$(
  CONFIG_DIR="$TMP/rs-note"; TICK_BOARD_AT=2026-10-24T12:00:00Z; mkdir -p "$CONFIG_DIR/store/in-review-seen"
  printf 'garbage\n' >"$CONFIG_DIR/store/in-review-seen/alpha"
  wake_review_pr() { echo 'o/r#61 60 ok/ok/-'; }
  wake_review_note alpha dan-claude-bot builder; awk '{print $2}' "$CONFIG_DIR/store/in-review/alpha")"
# The comment wake rides first in why= (N2): duty.sh keeps 200 bytes of it,
# and fresh ready issues on the same tick must not push it out (probe PB).
rs_asleep
rs_iss="$RS_I"; for i in $(seq 100 120); do rs_iss="$rs_iss"$'\n'"I $i 2026-10-24T12:00:00Z ready -"; done
ht_board "$rs_iss" "$RS_P" ''; rs_comment User danmt 2026-10-24T12:00:00Z 61
capture tick
rs_why="$(grep -o 'alpha: starting why=.*' <<<"$OUT" | head -1 | sed 's/^alpha: starting why=//')"
t review-sleep-the-comment-wake-rides-first 1 "$(case "$rs_why" in 'comment#o/r#61'|'comment#o/r#61,'*) echo 1 ;; *) echo 0 ;; esac)"
t review-sleep-the-box-sees-the-comment-wake 1 "$(printf '%s\n' "$rs_why" | head -c 200 | tr -d '\r\n' | tr ',' '\n' | grep -cx 'comment#o/r#61')"
echo stopped >"$STATE/alpha.state"; rm -f "$RS_FILE" "$RS_SEEN" "$STATE"/board.comments* "$STATE/board.direct"
sed -i '/^FLEET_BENCH="panelist"$/d' "$CONF/fleet.conf"

# ── #985: the maintain step is its own unit, never the tick's ───────────────
# A stub runner records each call and probes the host maintenance lock. An
# App on file makes the engine "configured" (its key does not sign; that is
# not what this asks).
ENG="$TMP/engine-app"
mkdir -p "$ENG"
printf '{"id": 1, "slug": "x"}\n' >"$ENG/app.json"
: >"$ENG/app.pem"
cat >"$TMP/maintain-stub.py" <<'PY'
import fcntl, os, sys
fd = os.open(os.path.join(os.environ["CREW_HOST_STATE_DIR"], ".host-maintenance.lock"), os.O_RDWR | os.O_CREAT)
try:
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    r = "free"
except OSError:
    r = "HELD"
with open(os.environ["MAINT_PROBE"], "a") as f:
    f.write("%s %s\n" % (r, " ".join(sys.argv[1:])))
PY
mt() { MAINT_PROBE="$TMP/maint-probe" CREW_ENGINE_DIR="$ENG" CREW_MAINTAIN_PY="$TMP/maintain-stub.py" "$@"; }
: >"$TMP/maint-probe"
mt capture tick
t tick-runs-no-maintain-step "" "$(cat "$TMP/maint-probe")"
: >"$TMP/maint-probe"
mt capture maintain
# The one fleet is named to the runner (#985: each fleet's step is its own);
# for a CREW_CONFIG_DIR outside the fleet index, its id is the directory.
t maintain-one-fleet-runs-its-repositories 1 "$(grep -cE '^free tick --fleet [^ ]+ o/r$' "$TMP/maint-probe")"
t maintain-is-in-the-job-log 1 "$(grep -c 'maintain run start$' "$CREW_HOST_STATE_DIR/host-maintenance.log")"
: >"$TMP/maint-probe"
mt capture maintain --dry-run
t maintain-dry-run-is-passed-on 1 "$(grep -cE '^free tick --dry-run --fleet [^ ]+ o/r$' "$TMP/maint-probe")"
# Over every fleet on the host, as its timer runs it: each scheduled fleet's
# one repository (FLEET_REPO, #1014), a fleet off the schedule not at all.
FL="$TMP/maint-fleets"
for f in one two off; do
  mkdir -p "$FL/$f"
  cp "$CONF/fleet.conf" "$CONF/notify-repos.txt" "$CONF/doctrine.conf" "$CONF/fleet.roster" "$FL/$f/"
done
printf 'FLEET_REPO=a/one\n' >>"$FL/one/fleet.conf"
printf 'FLEET_REPO=b/two\n' >>"$FL/two/fleet.conf"
printf 'FLEET_REPO=c/off\n' >>"$FL/off/fleet.conf"
echo 'HOST_SCHEDULE=off' >>"$FL/off/fleet.conf"
: >"$TMP/maint-probe"
OUT="$(mt env -u CREW_CONFIG_DIR CREW_FLEETS_DIR="$FL" HT_STATE="$STATE" PATH="$SHIM:$PATH" bash "$CLI" maintain 2>&1)"; RC=$?
t maintain-over-every-fleet-exits-0 0 "$RC"
# Each scheduled fleet with what it was given; the runner passes a repository
# two fleets share once (fleet-floor/test/maintain.py cli-tick-reads-each-fleet).
t maintain-over-every-fleet-names-each-scheduled-fleet-and-its-repositories "free tick --fleet one a/one --fleet two b/two" "$(cat "$TMP/maint-probe")"

suite_finish
