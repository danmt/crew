#!/usr/bin/env bash
# crew-gh.sh — `gh`, for a member whose fleet reads through the host (#1024).
#
# With HOST_MIRROR=1 in the staged fleet.conf, load_conf puts this script
# first on PATH under the name `gh` ($DUTY_DIR/.gh-shim/gh), so the duty
# scripts and the agent keep typing `gh …`. This script is the CONVENIENCE
# layer: it turns a `gh …` it understands into one of the host's typed read
# operations (floor/ghread.py, which is the boundary and validates every
# field again) and posts it on the bus as `gh-read`:
#
#   pr list|view|checks|diff   issue list|view   run list|view   repo view
#   api user
#   api [-X GET] [--paginate] repos/<owner>/<name>/…[?k=v&…] [-f k=v]…
#   api graphql -f query=<the engine's pull request query> -f owner=… -f name=… -F num=…
#     [-f me=…]       (`$me` is the member's login as the HOST knows it: the
#                      shim drops the box's, and the host fills its own in)
#   api [--paginate] notifications   (the member's unread threads, those of its
#                      repositories only, newest first, capped: #1024 PR 3b)
#
# An endpoint given as a URL is read only on https://api.github.com/ (the
# path after it); any other URL is not mapped.
#
# with the flags ghread_parse below knows. The ENGINE runs gh on the host as
# this member's own GitHub entry, scoped to its repositories, and writes the
# answer back into this box (`crew-gh.sh --deliver`, into $DUTY_DIR/ghread/<id>/).
# A --jq program runs HERE, on the host's raw JSON, never on the host.
#
# WRITES it knows (#1024 PR 2) go to the host's narrow tools instead
# (floor/ghwrite.py), each a bus type of its own, answered on the bus:
#
#   pr create -t … [-b …|-F …] [-B …] [-H …]   pr-create (always a draft)
#   pr edit N [-t …] [-b …|-F …]               pr-edit
#   pr edit N --add-label|--remove-label …     label-add / label-rm
#   pr edit N --add-reviewer …                 review-request
#   pr ready N [--undo]                        pr-ready / pr-draft
#   pr comment N -b …   issue comment N -b …   comment
#   issue edit N --add-label|--remove-label …  label-add / label-rm, or, for
#     with --add-assignee|--remove-assignee     claim-issue.sh's edits, issue-claim
#   api [-X POST] repos/R/issues/N/comments -f body=…            comment
#   api [-X POST] repos/R/pulls/N/requested_reviewers -f reviewers[]=…  review-request
#   api -X PATCH repos/R/pulls/N --input - (title, body)          pr-edit
#
# and #1024 PR 3b's:
#
#   pr close N [-c …]                          pr-close (the member's own PR)
#   api -X POST repos/R/pulls/N/reviews -f commit_id=… -f event=… -F body=@FILE
#                                              review-submit (FILE read HERE)
#   api -X DELETE repos/O/N/git/refs/heads/B   branch-delete (its own fork's)
#   api -X DELETE repos/R/issues/N/labels/L    label-rm (`attention`: L-ATT)
#   api -X PATCH notifications/threads/ID      notification-read
#   issue edit N --add-label|--remove-label <LABEL_SET_ASIDE>   issue-claim aside-on|aside-off
#   issue edit N --remove-label <claimed> --remove-assignee ME --add-label <ready>
#                                              issue-claim hand-back: a cancel's, or,
#                                              with no order, the member's release
#                                              of its own claim (attention.txt)
#
# `issue edit --add-assignee|--remove-assignee NAME` names NAME to the host,
# which assigns or unassigns only the member itself (`@me`, or its login).
# Bodies keep their trailing newlines.
#
# ANYTHING ELSE — another write, auth, --web, --watch, --template, a search, an
# unknown flag, any other graphql — runs the box's own gh, unchanged, until
# #1024's PR 3 takes the box's token away and refuses it. What was piped in
# (`-F -`, `--input -`) is kept in a file before anything is parsed, so the
# box's gh gets it whole.
#
# What gh would have read from the working directory, the shim reads: the
# checkout's repository, and for `pr view|checks|diff` with no pull request
# named, the current branch as <fork-owner>:<branch>.
#
#   crew-gh.sh --parse ARGS…    prints the request it would post (and `jq: <prog>`), or fails
#   crew-gh.sh --deliver ID     the host's half: stdin is
#                                 CREW-GH 1 <rc> <stdout bytes> <stderr bytes>
#                                 <stdout><stderr>
#
# Waits CREW_GH_WAIT_S (120) for the engine; a bus rejection is said at once.
set -uo pipefail
export LC_ALL=C
DUTY_DIR="${DUTY_DIR:-$HOME/duty}"
ANSWERS="$DUTY_DIR/ghread"
WAIT_S="${CREW_GH_WAIT_S:-120}"
SELF="$(readlink -f "${BASH_SOURCE[0]}")"
BIN="$(dirname "$SELF")"

id_ok() { [[ "$1" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$ ]]; }

# What gh would have read from the working directory.
ghread_cwd() {
  local u
  CWD_REPO="$(git config --get crew.fork-upstream 2>/dev/null || git config --get crew.mirror-repo 2>/dev/null || true)"
  if [ -z "$CWD_REPO" ]; then
    u="$(git config --get remote.origin.url 2>/dev/null || true)"; u="${u%.git}"
    case "$u" in https://github.com/*/*) CWD_REPO="${u#https://github.com/}" ;; git@github.com:*/*) CWD_REPO="${u#git@github.com:}" ;; esac
  fi
  CWD_BRANCH="$(git symbolic-ref --short -q HEAD 2>/dev/null || true)"
  u="$(git config --get crew.fork-repository 2>/dev/null || true)"
  [ -z "$CWD_BRANCH" ] || [ -z "$u" ] || CWD_BRANCH="${u%%/*}:$CWD_BRANCH"
}

_set()  { REQ="$(jq -c --arg k "$1" --arg v "$2" '. + {($k): $v}' <<<"$REQ")"; }
_true() { REQ="$(jq -c --arg k "$1" '. + {($k): true}' <<<"$REQ")"; }
_add()  { REQ="$(jq -c --arg k "$1" --arg v "$2" '.[$k] += [$v]' <<<"$REQ")"; }
_json() { REQ="$(jq -c --arg v "$1" '. + {fields: ($v | split(","))}' <<<"$REQ")"; }
_qset() { REQ="$(jq -c --arg k "$1" --arg v "$2" '.query += {($k): $v}' <<<"$REQ")"; }

# ghread_parse ARGS… — sets REQ (the typed request) and JQ (a --jq program,
# run here); returns 1 for anything it does not map, which the real gh runs.
ghread_parse() {
  local cmd="${1:-}" sub="${2:-}" op="" a v flag pos=() repo="" method="" endpoint="" k
  local -A takes=()
  REQ='{}'; JQ=""
  case "$cmd $sub" in
    "pr list") op=pr_list
      takes=([-s]=state [--state]=state [-A]=author [--author]=author [-H]=head [--head]=head
             [-B]=base [--base]=base [-l]=+labels [--label]=+labels [-L]=limit [--limit]=limit) ;;
    "issue list") op=issue_list
      takes=([-s]=state [--state]=state [-A]=author [--author]=author [-a]=assignee [--assignee]=assignee
             [-l]=+labels [--label]=+labels [-L]=limit [--limit]=limit) ;;
    "pr view") op=pr_view; takes=([-c]=!comments [--comments]=!comments) ;;
    "pr checks") op=pr_checks ;;
    "pr diff") op=pr_diff; takes=([--name-only]=!name_only [--patch]=!patch [--color]=-) ;;
    "issue view") op=issue_view; takes=([-c]=!comments [--comments]=!comments) ;;
    "run list") op=run_list
      takes=([-b]=branch [--branch]=branch [-w]=workflow [--workflow]=workflow [-s]=status [--status]=status
             [-c]=commit [--commit]=commit [-L]=limit [--limit]=limit) ;;
    "run view") op=run_view; takes=([-j]=job [--job]=job [--log]='!log' [--log-failed]='!log_failed') ;;
    "repo view") op=repo_view ;;
    api*) ghread_parse_api "${@:2}"; return ;;
    *) return 1 ;;
  esac
  shift 2
  takes+=([-R]=repo [--repo]=repo [--json]=json [-q]=jq [--jq]=jq)
  while [ $# -gt 0 ]; do
    a="$1"; shift
    case "$a" in
      --) pos+=("$@"); break ;;
      --*=*) flag="${a%%=*}"; v="${a#*=}"; [ -n "${takes[$flag]:-}" ] && [ "${takes[$flag]:0:1}" != '!' ] || return 1 ;;
      -*) flag="$a"; [ -n "${takes[$flag]:-}" ] || return 1
          if [ "${takes[$flag]:0:1}" != '!' ]; then [ $# -gt 0 ] || return 1; v="$1"; shift; fi ;;
      *) pos+=("$a"); continue ;;
    esac
    k="${takes[$flag]}"
    case "$k" in
      repo) repo="$v" ;;
      json) _json "$v" ;;
      jq) JQ="$v" ;;
      -) ;;
      '!log') _set mode log ;;
      '!log_failed') _set mode log_failed ;;
      '!'*) _true "${k#!}" ;;
      +*) _add "${k#+}" "$v" ;;
      *) _set "$k" "$v" ;;
    esac
  done
  [ ${#pos[@]} -le 1 ] || return 1
  case "$op" in
    pr_view|pr_checks|pr_diff)
      v="${pos[0]:-$CWD_BRANCH}"; v="${v#\#}"; [ -n "$v" ] || return 1
      case "$v" in *://*) return 1 ;; esac
      _set pr "$v" ;;
    issue_view) v="${pos[0]:-}"; v="${v#\#}"; [[ "$v" =~ ^[0-9]+$ ]] || return 1; _set number "$v" ;;
    run_view) [[ "${pos[0]:-}" =~ ^[0-9]+$ ]] || return 1; _set run "${pos[0]}" ;;
    repo_view) [ -z "$repo" ] || return 1; repo="${pos[0]:-}" ;;
    *) [ ${#pos[@]} -eq 0 ] || return 1 ;;
  esac
  repo="${repo:-$CWD_REPO}"
  [ -z "$repo" ] || _set repo "$repo"
  _set op "$op"
}

# api_endpoint ENDPOINT — gh's endpoint as a path: a leading `/` dropped, and
# a URL only on https://api.github.com/ (the path after it; the host checks
# that path as any other). Any other URL: rc 1, not mapped (#1024 PR 3b, m1).
api_endpoint() {
  local e="$1"
  case "$e" in
    https://api.github.com/*) e="${e#https://api.github.com/}" ;;
    *://*) return 1 ;;
  esac
  printf '%s\n' "${e#/}"
}

# api: GET of user or repos/…, or the engine's pull request graphql query.
ghread_parse_api() {
  local a v flag method="" endpoint="" paginate=0 fields=() q kv qs=()
  while [ $# -gt 0 ]; do
    a="$1"; shift
    case "$a" in
      -X|--method) [ $# -gt 0 ] || return 1; method="${1^^}"; shift ;;
      -X?*) method="${a#-X}"; method="${method^^}" ;;
      --method=*) method="${a#--method=}"; method="${method^^}" ;;
      -f|-F|--field|--raw-field) [ $# -gt 0 ] || return 1; fields+=("$a" "$1"); shift ;;
      --field=*|--raw-field=*) fields+=("${a%%=*}" "${a#*=}") ;;
      -q|--jq) [ $# -gt 0 ] || return 1; JQ="$1"; shift ;;
      --jq=*) JQ="${a#--jq=}" ;;
      --paginate) paginate=1 ;;
      -*) return 1 ;;
      *) [ -z "$endpoint" ] || return 1; endpoint="$a" ;;
    esac
  done
  endpoint="$(api_endpoint "$endpoint")" || return 1
  [ -z "$method" ] || [ "$method" = GET ] || return 1
  if [ "$endpoint" = graphql ]; then
    [ -z "$method" ] && [ "$paginate" -eq 0 ] || return 1
    local query="" owner="" name="" num="" i
    for ((i = 0; i < ${#fields[@]}; i += 2)); do
      kv="${fields[i+1]}"
      case "${fields[i]}:$kv" in
        *:*=@*) return 1 ;;
        -f:query=*|--raw-field:query=*) query="${kv#query=}" ;;
        -f:owner=*|--raw-field:owner=*|-F:owner=*|--field:owner=*) owner="${kv#owner=}" ;;
        -f:name=*|--raw-field:name=*|-F:name=*|--field:name=*) name="${kv#name=}" ;;
        -F:num=*|--field:num=*) num="${kv#num=}" ;;
        # `$me`: the host fills in the member's own login; the box's is dropped.
        -f:me=*|--raw-field:me=*|-F:me=*|--field:me=*) ;;
        *) return 1 ;;
      esac
    done
    [ -n "$query" ] && [ -n "$owner" ] && [ -n "$name" ] && [[ "$num" =~ ^[0-9]+$ ]] || return 1
    _set op graphql_pr; _set repo "$owner/$name"; _set number "$num"; _set query "$query"
    return 0
  fi
  # Fields without a method make gh POST: not a read.
  [ ${#fields[@]} -eq 0 ] || [ "$method" = GET ] || return 1
  if [ "$endpoint" = user ]; then
    [ ${#fields[@]} -eq 0 ] && [ "$paginate" -eq 0 ] || return 1
    _set op user; return 0
  fi
  if [ "$endpoint" = notifications ]; then
    [ ${#fields[@]} -eq 0 ] || return 1
    _set op notifications; return 0
  fi
  [ -z "$CWD_REPO" ] || { endpoint="${endpoint//\{owner\}/${CWD_REPO%%/*}}"; endpoint="${endpoint//\{repo\}/${CWD_REPO#*/}}"; }
  case "$endpoint" in repos/?*/?*) ;; *) return 1 ;; esac
  REQ='{"query":{}}'
  q=""; [[ "$endpoint" != *\?* ]] || { q="${endpoint#*\?}"; endpoint="${endpoint%%\?*}"; }
  [[ "$q" != *[%+]* ]] || return 1
  if [ -n "$q" ]; then
    IFS='&' read -ra qs <<<"$q"
    for a in "${qs[@]}"; do [ -z "$a" ] || _qset "${a%%=*}" "${a#*=}"; done
  fi
  local i
  for ((i = 0; i < ${#fields[@]}; i += 2)); do
    kv="${fields[i+1]}"; [[ "$kv" == *=* && "${kv#*=}" != @* ]] || return 1
    _qset "${kv%%=*}" "${kv#*=}"
  done
  _set op api_get; _set path "$endpoint"
  [ "$paginate" -eq 0 ] || REQ="$(jq -c '. + {paginate: true}' <<<"$REQ")"
}

# --- writes (#1024 PR 2) --------------------------------------------------------
# ghwrite_parse ARGS… — a gh write this shim knows, as the host's narrow tools
# (floor/ghwrite.py): sets WT (their bus types, in order), WB (each one's
# body) and WOUT (what gh would have printed: url, json or nothing); returns 1
# for anything else, which the box's own gh runs (refused from PR 3).

# conf_label KEY DEFAULT — a label name from the box's conf, as the engine reads it.
conf_label() {
  local v
  v="$(bash -c 'for f in "$1/fleet.defaults.conf" "$1/fleet.conf"; do [ ! -r "$f" ] || source "$f"; done >/dev/null 2>&1
    printf "%s" "${!2:-}"' _ "${CONF_DIR:-$DUTY_DIR/conf}" "$1" 2>/dev/null </dev/null)" || v="" # Decision-path empty fallback: the shipped default name below.
  printf '%s\n' "${v:-$2}"
}

_w() { WT+=("$1"); WB+=("$2"); }
# STDIN: what was piped to this gh, kept whole in a file before anything is
# parsed (stdin_keep), so a command the shim does not map gets it back,
# byte for byte, when the box's own gh runs it (#1024 PR 2, round 1).
STDIN_BUF=""
stdin_keep() {
  local a
  for a in "$@"; do
    case "$a" in
      -|-F-|--body-file=-|--input=-)
        STDIN_BUF="$(mktemp "${TMPDIR:-/tmp}/crew-gh-stdin.XXXXXX")" || return 1
        trap 'rm -f -- "$STDIN_BUF"' EXIT
        cat >"$STDIN_BUF" || return 1
        return 0 ;;
    esac
  done
}
_stdin() { if [ -n "$STDIN_BUF" ]; then cat -- "$STDIN_BUF"; else cat; fi; }
_body_file() { if [ "$1" = - ]; then _stdin; else cat -- "$1"; fi; }
# _text VAR CMD… — CMD's output into VAR, trailing newlines and all.
_text() { local _t; _t="$("${@:2}" && printf x)" || return 1; printf -v "$1" '%s' "${_t%x}"; }

ghwrite_parse() {
  local cmd="${1:-}" sub="${2:-}" a v repo="" num="" title="" body="" has_title=0 has_body=0 base="" head="" undo=0
  local -a pos=() addl=() rml=() adda=() rma=() revs=()
  WT=() WB=() WOUT=""
  case "$cmd $sub" in
    "pr create"|"pr edit"|"pr ready"|"pr comment"|"issue comment"|"issue edit"|"pr close") shift 2 ;;
    api*) shift; ghwrite_parse_api "$@"; return ;;
    *) return 1 ;;
  esac
  while [ $# -gt 0 ]; do
    a="$1"; shift
    case "$a" in --*=*) v="${a#*=}"; a="${a%%=*}"; set -- "$v" "$@" ;; esac
    case "$a" in
      -R|--repo) [ $# -gt 0 ] || return 1; repo="$1"; shift ;;
      -t|--title) [ $# -gt 0 ] || return 1; title="$1"; has_title=1; shift ;;
      -b|--body) [ "$cmd $sub" != "pr close" ] && [ $# -gt 0 ] || return 1; body="$1"; has_body=1; shift ;;
      -c|--comment) [ "$cmd $sub" = "pr close" ] && [ $# -gt 0 ] || return 1; body="$1"; has_body=1; shift ;;
      -F|--body-file) [ "$cmd $sub" != "pr close" ] && [ $# -gt 0 ] || return 1; _text body _body_file "$1" || return 1; has_body=1; shift ;;
      -B|--base) [ "$cmd $sub" = "pr create" ] && [ $# -gt 0 ] || return 1; base="$1"; shift ;;
      -H|--head) [ "$cmd $sub" = "pr create" ] && [ $# -gt 0 ] || return 1; head="${1##*:}"; shift ;;
      -d|--draft) [ "$cmd $sub" = "pr create" ] || return 1 ;;
      --undo) [ "$cmd $sub" = "pr ready" ] || return 1; undo=1 ;;
      --add-label) [ $# -gt 0 ] || return 1; IFS=, read -ra v <<<"$1"; addl+=("${v[@]}"); shift ;;
      --remove-label) [ $# -gt 0 ] || return 1; IFS=, read -ra v <<<"$1"; rml+=("${v[@]}"); shift ;;
      --add-assignee) [ "$cmd" = issue ] && [ $# -gt 0 ] || return 1; adda+=("$1"); shift ;;
      --remove-assignee) [ "$cmd" = issue ] && [ $# -gt 0 ] || return 1; rma+=("$1"); shift ;;
      --add-reviewer) [ "$cmd $sub" = "pr edit" ] && [ $# -gt 0 ] || return 1; IFS=, read -ra v <<<"$1"; revs+=("${v[@]}"); shift ;;
      --) pos+=("$@"); break ;;
      -*) return 1 ;;
      *) pos+=("$a") ;;
    esac
  done
  [ ${#pos[@]} -le 1 ] || return 1
  num="${pos[0]:-}"; num="${num#\#}"
  repo="${repo:-$CWD_REPO}"
  local r=(--arg repo "$repo")
  # shellcheck disable=SC2016 # a jq program, its $repo jq's
  local rj='(if $repo == "" then {} else {repo: $repo} end)'
  case "$cmd $sub" in
    "pr create")
      [ -z "$num" ] && [ "$has_title" = 1 ] || return 1
      head="${head:-${CWD_BRANCH##*:}}"; [ -n "$head" ] || return 1
      _w pr-create "$(jq -nc "${r[@]}" --arg b "$head" --arg base "$base" --arg t "$title" --arg body "$body" \
        "$rj + {branch: \$b, title: \$t, body: \$body} + (if \$base == \"\" then {} else {base: \$base} end)")"
      WOUT=url; return 0 ;;
  esac
  [[ "$num" =~ ^[0-9]{1,9}$ ]] || return 1
  local n=(--argjson n "$num")
  case "$cmd $sub" in
    "pr ready")
      [ "$has_title$has_body" = 00 ] && [ ${#addl[@]} -eq 0 ] && [ ${#rml[@]} -eq 0 ] || return 1
      _w "$([ "$undo" = 1 ] && echo pr-draft || echo pr-ready)" "$(jq -nc "${r[@]}" "${n[@]}" "$rj + {pr: \$n}")" ;;
    "pr comment"|"issue comment")
      [ "$has_body" = 1 ] && [ "$has_title" = 0 ] && [ ${#addl[@]} -eq 0 ] && [ ${#rml[@]} -eq 0 ] || return 1
      _w comment "$(jq -nc "${r[@]}" "${n[@]}" --arg body "$body" "$rj + {number: \$n, body: \$body}")" ;;
    "pr close")
      [ "$has_title" = 0 ] && [ ${#addl[@]} -eq 0 ] && [ ${#rml[@]} -eq 0 ] || return 1
      _w pr-close "$(jq -nc "${r[@]}" "${n[@]}" --arg c "$body" --argjson hc "$has_body" \
        "$rj + {pr: \$n} + (if \$hc == 1 then {comment: \$c} else {} end)")"
      WOUT=""; return 0 ;;
    "pr edit"|"issue edit")
      if [ "$cmd" = issue ]; then
        [ "$has_title$has_body" = 00 ] || return 1
        ghwrite_issue_edit "$num" || return 1
      elif [ "$has_title$has_body" != 00 ]; then
        _w pr-edit "$(jq -nc "${r[@]}" "${n[@]}" --arg t "$title" --arg body "$body" --argjson ht "$has_title" --argjson hb "$has_body" \
          "$rj + {pr: \$n} + (if \$ht == 1 then {title: \$t} else {} end) + (if \$hb == 1 then {body: \$body} else {} end)")"
      fi
      if [ "$cmd" = pr ]; then
        [ ${#rml[@]} -eq 0 ] || _w label-rm "$(jq -nc "${r[@]}" "${n[@]}" '$ARGS.positional as $l | '"$rj"' + {number: $n, labels: $l}' --args "${rml[@]}")"
        [ ${#addl[@]} -eq 0 ] || _w label-add "$(jq -nc "${r[@]}" "${n[@]}" '$ARGS.positional as $l | '"$rj"' + {number: $n, labels: $l}' --args "${addl[@]}")"
        [ ${#revs[@]} -eq 0 ] || _w review-request "$(jq -nc "${r[@]}" "${n[@]}" '$ARGS.positional as $l | '"$rj"' + {pr: $n, reviewers: $l}' --args "${revs[@]}")"
      fi
      [ ${#WT[@]} -gt 0 ] || return 1 ;;
  esac
  WOUT=url
}

# ghwrite_issue_edit NUM — `gh issue edit`'s labels and assignees: claim-issue.sh's
# three edits as issue-claim, any other label as label-add/label-rm. Uses
# the caller's r, rj, n, addl, rml, adda, rma.
ghwrite_issue_edit() {
  local ready claimed aside sig x
  ready="$(conf_label LABEL_READY ready)" claimed="$(conf_label LABEL_CLAIMED claimed)"
  aside="$(conf_label LABEL_SET_ASIDE set-aside)"
  sig="a${#adda[@]}r${#rma[@]}"
  for x in "${addl[@]}" "${rml[@]}"; do
    if [ "$x" = "$ready" ] || [ "$x" = "$claimed" ]; then sig="$sig:claimlabels"; break; fi
  done
  for x in "${addl[@]}" "${rml[@]}"; do
    if [ "$x" = "$aside" ]; then sig="$sig:aside"; break; fi
  done
  # The assignee named goes to the host, which assigns or unassigns only the
  # member itself (`@me`, or its own login): never another name.
  _claim() {
    _w issue-claim "$(jq -nc "${r[@]}" "${n[@]}" --arg a "$1" --arg who "${2:-}" \
      "$rj + {number: \$n, action: \$a} + (if \$who == \"\" then {} else {assignee: \$who} end)")"
  }
  case "$sig" in
    a1r0:claimlabels)
      [ "${addl[*]}" = "$claimed" ] && [ "${rml[*]}" = "$ready" ] || return 1; _claim claim "${adda[0]}" ;;
    a0r1) [ ${#addl[@]} -eq 0 ] && [ ${#rml[@]} -eq 0 ] || return 1; _claim withdraw "${rma[0]}" ;;
    a0r0:claimlabels)
      [ "${addl[*]}" = "$ready" ] && { [ ${#rml[@]} -eq 0 ] || [ "${rml[*]}" = "$claimed" ]; } || return 1
      _claim restore ;;
    # The operator's task orders (#1013), checked by the host against its
    # own record: `set-aside` on or off alone, and a cancel's hand-back —
    # which, with no cancel on record, is the member's release of its own
    # claim (the attention session's one command; the host's release()).
    a0r0:aside)
      if [ "${addl[*]}" = "$aside" ] && [ ${#rml[@]} -eq 0 ]; then _claim aside-on
      elif [ "${rml[*]}" = "$aside" ] && [ ${#addl[@]} -eq 0 ]; then _claim aside-off
      else return 1; fi ;;
    a0r1:claimlabels)
      [ "${rml[*]}" = "$claimed" ] && [ "${addl[*]}" = "$ready" ] || return 1; _claim hand-back "${rma[0]}" ;;
    a0r0)
      [ ${#rml[@]} -eq 0 ] || _w label-rm "$(jq -nc "${r[@]}" "${n[@]}" '$ARGS.positional as $l | '"$rj"' + {number: $n, labels: $l}' --args "${rml[@]}")"
      [ ${#addl[@]} -eq 0 ] || _w label-add "$(jq -nc "${r[@]}" "${n[@]}" '$ARGS.positional as $l | '"$rj"' + {number: $n, labels: $l}' --args "${addl[@]}")" ;;
    *) return 1 ;;
  esac
  [ ${#WT[@]} -gt 0 ]
}

# ghwrite_parse_api ARGS… — the duty scripts' gh api writes: a comment
# (post-once.sh), a review request (_request_panel, the handoff) and a PR's
# title or body (_mirror_rounds' PATCH --input -).
ghwrite_parse_api() {
  local a method="" endpoint="" input="" kv k v
  local -a fields=() revs=()
  while [ $# -gt 0 ]; do
    a="$1"; shift
    case "$a" in
      -X|--method) [ $# -gt 0 ] || return 1; method="${1^^}"; shift ;;
      -X?*) method="${a#-X}"; method="${method^^}" ;;
      --method=*) method="${a#--method=}"; method="${method^^}" ;;
      -f|-F|--field|--raw-field) [ $# -gt 0 ] || return 1; fields+=("$a" "$1"); shift ;;
      --field=*|--raw-field=*) fields+=("${a%%=*}" "${a#*=}") ;;
      --input) [ $# -gt 0 ] || return 1; input="$1"; shift ;;
      --input=*) input="${a#--input=}" ;;
      -*) return 1 ;;
      *) [ -z "$endpoint" ] || return 1; endpoint="$a" ;;
    esac
  done
  endpoint="$(api_endpoint "$endpoint")" || return 1
  # Fields or an input without a method make gh POST.
  if [ -z "$method" ] && { [ ${#fields[@]} -gt 0 ] || [ -n "$input" ]; }; then method=POST; fi
  local body="" has_title=0 has_body=0 title="" i commit="" event="" bodyat=""
  # Bodiless writes on their own paths (#1024 PR 3b): nothing else goes with them.
  if [ "$method" = DELETE ] || [ "$method" = PATCH ]; then
    if [ ${#fields[@]} -eq 0 ] && [ -z "$input" ]; then
      ghwrite_parse_api_bare "$method" "$endpoint"; return
    fi
  fi
  for ((i = 0; i < ${#fields[@]}; i += 2)); do
    kv="${fields[i+1]}"; [[ "$kv" == *=* ]] || return 1
    k="${kv%%=*}" v="${kv#*=}"
    case "${fields[i]}:$k" in
      # A review's body file (submit-verdict.sh's `-F body=@FILE`), read as
      # gh would read it: in the box, below, its bytes then sent as text —
      # never a file the host reads. For a review only.
      -F:body|--field:body) if [[ "$v" == @?* ]]; then bodyat="${v#@}"; fi ;;
      -F:*|--field:*) [[ "$v" != @* ]] || return 1 ;;
    esac
    case "$k" in
      body) body="$v"; has_body=1 ;;
      title) title="$v"; has_title=1 ;;
      'reviewers[]') revs+=("$v") ;;
      commit_id) commit="$v" ;;
      event) event="$v" ;;
      *) return 1 ;;
    esac
  done
  if [[ "$endpoint" =~ ^repos/([A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*)/pulls/([0-9]{1,9})/reviews$ ]]; then
    [ "$method" = POST ] && [ -z "$input" ] && [ -n "$commit" ] && [ -n "$event" ] && [ "$has_body" = 1 ] \
      && [ "$has_title" = 0 ] && [ ${#revs[@]} -eq 0 ] || return 1
    # An unreadable file is unmapped: the real gh that runs next says why.
    if [ -n "$bodyat" ]; then _text body _body_file "$bodyat" 2>/dev/null || return 1; fi
    _w review-submit "$(jq -nc --arg repo "${BASH_REMATCH[1]}" --argjson n "${BASH_REMATCH[2]}" --arg h "$commit" \
      --arg e "$event" --arg body "$body" '{repo: $repo, pr: $n, head: $h, event: $e, body: $body}')"
    WOUT=json; return 0
  fi
  [ -z "$commit$event$bodyat" ] || return 1
  if [ -n "$input" ]; then
    [ "$input" = - ] || return 1
    [ ${#fields[@]} -eq 0 ] || return 1
    _text v _stdin || return 1
    jq -e 'type == "object" and (keys - ["title", "body"] | length == 0) and ([.[] | strings] | length) == length' >/dev/null 2>&1 <<<"$v" || return 1
    if jq -e 'has("title")' >/dev/null <<<"$v"; then _text title jq -j .title <<<"$v" || return 1; has_title=1; fi
    if jq -e 'has("body")' >/dev/null <<<"$v"; then _text body jq -j .body <<<"$v" || return 1; has_body=1; fi
  fi
  [[ "$endpoint" =~ ^repos/([A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*)/(issues|pulls)/([0-9]{1,9})(/[a-z_]+)?$ ]] || return 1
  local repo="${BASH_REMATCH[1]}" kind="${BASH_REMATCH[2]}" num="${BASH_REMATCH[3]}" tail="${BASH_REMATCH[4]}"
  case "$method $kind$tail" in
    "POST issues/comments")
      [ "$has_body" = 1 ] && [ "$has_title" = 0 ] && [ ${#revs[@]} -eq 0 ] || return 1
      _w comment "$(jq -nc --arg repo "$repo" --argjson n "$num" --arg body "$body" '{repo: $repo, number: $n, body: $body}')" ;;
    "POST pulls/requested_reviewers")
      [ ${#revs[@]} -gt 0 ] && [ "$has_body$has_title" = 00 ] || return 1
      _w review-request "$(jq -nc --arg repo "$repo" --argjson n "$num" '{repo: $repo, pr: $n, reviewers: $ARGS.positional}' --args "${revs[@]}")" ;;
    "PATCH pulls")
      [ "$has_body$has_title" != 00 ] && [ ${#revs[@]} -eq 0 ] || return 1
      _w pr-edit "$(jq -nc --arg repo "$repo" --argjson n "$num" --arg t "$title" --arg body "$body" --argjson ht "$has_title" --argjson hb "$has_body" \
        '{repo: $repo, pr: $n} + (if $ht == 1 then {title: $t} else {} end) + (if $hb == 1 then {body: $body} else {} end)')" ;;
    *) return 1 ;;
  esac
  WOUT=json
}

# ghwrite_parse_api_bare METHOD ENDPOINT — the writes with no fields: a
# branch of the fork deleted, a label off, a notification thread read.
ghwrite_parse_api_bare() {
  local m="$1" e="$2" rp='[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*'
  WOUT=""
  if [ "$m" = DELETE ] && [[ "$e" =~ ^repos/($rp)/git/refs/heads/([A-Za-z0-9_][A-Za-z0-9._/-]{0,199})$ ]]; then
    local fork="${BASH_REMATCH[1]}" branch="${BASH_REMATCH[2]}"
    # No repository: the host takes the member's own (one per fleet, #1014),
    # whose PRs say whether the branch may go.
    _w branch-delete "$(jq -nc --arg f "$fork" --arg b "$branch" '{fork: $f, branch: $b}')"
  elif [ "$m" = DELETE ] && [[ "$e" =~ ^repos/($rp)/issues/([0-9]{1,9})/labels/([^%/?#]{1,100})$ ]]; then
    _w label-rm "$(jq -nc --arg repo "${BASH_REMATCH[1]}" --argjson n "${BASH_REMATCH[2]}" --arg l "${BASH_REMATCH[3]}" \
      '{repo: $repo, number: $n, labels: [$l]}')"
  elif [ "$m" = PATCH ] && [[ "$e" =~ ^notifications/threads/([0-9]{1,20})$ ]]; then
    _w notification-read "$(jq -nc --arg t "${BASH_REMATCH[1]}" '{thread: $t}')"
  else
    return 1
  fi
}

# wait_reply ID — the host's reply to ID, into RJSON; 1 when none came in time.
wait_reply() {
  local reply="$DUTY_DIR/inbox/new/$1.reply" deadline=$(( $(date +%s) + WAIT_S ))
  while [ ! -f "$reply" ]; do
    [ "$(date +%s)" -lt "$deadline" ] || return 1
    sleep 0.2
  done
  RJSON="$(cat -- "$reply")"
  mkdir -p "$DUTY_DIR/inbox/cur" && mv -f -- "$reply" "$DUTY_DIR/inbox/cur/" 2>/dev/null
  return 0
}

# ghwrite_run — post each write in turn; the first that is not done stops the rest.
ghwrite_run() {
  local i id outcome url="" number=""
  for i in "${!WT[@]}"; do
    id="$("$BIN/crew-post.sh" "${WT[i]}" --body "${WB[i]}" </dev/null)" \
      || { echo "crew-gh: the write could not be posted to the host" >&2; return 1; }
    wait_reply "$id" || { echo "crew-gh: the host did not answer within ${WAIT_S}s (is the floor running?)" >&2; return 1; }
    outcome="$(jq -r '.outcome // "failed"' <<<"$RJSON" 2>/dev/null)"
    if [ "$outcome" != "done" ]; then
      echo "crew-gh: the host $([ "$outcome" = failed ] && echo "could not make" || echo refused) this ${WT[i]}: $(jq -r '.reason // "no reason given"' <<<"$RJSON" 2>/dev/null)" >&2
      return 1
    fi
    url="$(jq -r '.url // empty' <<<"$RJSON")" number="$(jq -r '.number // empty' <<<"$RJSON")"
  done
  case "$WOUT" in
    url) [ -z "$url" ] || printf '%s\n' "$url" ;;
    json) jq -nc --arg u "$url" --arg n "$number" '{html_url: $u} + (if $n == "" then {} else {number: ($n | tonumber)} end)' ;;
  esac
  return 0
}

real_gh() { # the box's own gh: the first on PATH that is not this script
  local d g
  if [ -n "${CREW_GH_REAL:-}" ]; then printf '%s\n' "$CREW_GH_REAL"; return 0; fi
  IFS=: read -ra dirs <<<"$PATH"
  for d in "${dirs[@]}"; do
    g="$d/gh"
    if [ -x "$g" ] && [ ! -d "$g" ] && [ "$(readlink -f "$g")" != "$SELF" ]; then
      printf '%s\n' "$g"; return 0
    fi
  done
  return 1
}

deliver() { # ID — stdin: the framed answer
  local id="$1" magic ver rc nout nerr tmp
  id_ok "$id" || { echo "crew-gh: '$id' is not a message id" >&2; exit 2; }
  IFS=' ' read -r magic ver rc nout nerr || { echo "crew-gh: no header" >&2; exit 2; }
  [ "$magic $ver" = "CREW-GH 1" ] || { echo "crew-gh: not an answer this version reads" >&2; exit 2; }
  [[ "$rc" =~ ^[0-9]{1,3}$ && "$nout" =~ ^[0-9]{1,12}$ && "$nerr" =~ ^[0-9]{1,12}$ ]] \
    || { echo "crew-gh: a malformed header" >&2; exit 2; }
  mkdir -p "$ANSWERS" || exit 1
  tmp="$(mktemp -d "$ANSWERS/.in.XXXXXX")" || exit 1
  if head -c "$nout" >"$tmp/out" && head -c "$nerr" >"$tmp/err" \
     && [ "$(stat -c %s "$tmp/out")" = "$nout" ] && [ "$(stat -c %s "$tmp/err")" = "$nerr" ] \
     && printf '%s\n' "$rc" >"$tmp/rc" && mv -T "$tmp" "$ANSWERS/$id"; then
    exit 0
  fi
  rm -rf "$tmp"
  echo "crew-gh: the answer to $id could not be written whole" >&2
  exit 1
}

case "${1:-}" in
  --deliver) deliver "${2:-}" ;;
  --parse)
    shift; command -v jq >/dev/null || exit 1
    stdin_keep "$@" || exit 1
    ghread_cwd
    if ghread_parse "$@"; then
      printf '%s\n' "$REQ"; [ -z "$JQ" ] || printf 'jq: %s\n' "$JQ"
      exit 0
    fi
    ghwrite_parse "$@" || exit 1
    for i in "${!WT[@]}"; do printf 'write %s %s\n' "${WT[i]}" "${WB[i]}"; done
    exit 0 ;;
esac

passthrough() {
  local g
  g="$(real_gh)" || { echo "crew-gh: no gh on PATH for '$*'" >&2; exit 127; }
  # What was piped in and kept goes to the box's gh whole.
  if [ -n "$STDIN_BUF" ]; then exec 0<"$STDIN_BUF"; rm -f -- "$STDIN_BUF"; fi
  exec "$g" "$@"
}

command -v jq >/dev/null || passthrough "$@"
stdin_keep "$@" || { echo "crew-gh: what was piped in could not be kept" >&2; exit 1; }
ghread_cwd
if ! ghread_parse "$@"; then
  # A write this shim knows goes to the host's tools; any other to the box's gh.
  if ghwrite_parse "$@"; then ghwrite_run; exit $?; fi
  passthrough "$@"
fi

# Answers nobody read (a shim that gave up) go after an hour.
find "$ANSWERS" -mindepth 1 -maxdepth 1 -mmin +60 -exec rm -rf {} + 2>/dev/null || true
id="$("$BIN/crew-post.sh" gh-read --body "$REQ")" \
  || { echo "crew-gh: the read could not be posted to the host" >&2; exit 1; }
deadline=$(( $(date +%s) + WAIT_S ))
reply="$DUTY_DIR/inbox/new/$id.reply"
while :; do
  if [ -f "$ANSWERS/$id/rc" ]; then
    rc="$(cat -- "$ANSWERS/$id/rc")"
    if [ -n "$JQ" ] && [ "${rc:-1}" = 0 ]; then
      jq -r " $JQ" <"$ANSWERS/$id/out"; rc=$?  # the space: a program is never read as a flag
      [ "$rc" -eq 0 ] || rc=1
    else
      cat -- "$ANSWERS/$id/out"
    fi
    cat -- "$ANSWERS/$id/err" >&2
    rm -rf -- "${ANSWERS:?}/$id"
    [ ! -f "$reply" ] || mv -f -- "$reply" "$DUTY_DIR/inbox/cur/" 2>/dev/null || true
    exit "${rc:-1}"
  fi
  if [ -f "$reply" ] && [ "$(jq -r '.outcome // empty' "$reply" 2>/dev/null)" = rejected ]; then
    echo "crew-gh: the host refused this read: $(jq -r '.reason // "no reason given"' "$reply")" >&2
    mkdir -p "$DUTY_DIR/inbox/cur" && mv -f -- "$reply" "$DUTY_DIR/inbox/cur/" 2>/dev/null
    exit 1
  fi
  [ "$(date +%s)" -lt "$deadline" ] || { echo "crew-gh: the host did not answer within ${WAIT_S}s (is the floor running?)" >&2; exit 1; }
  sleep 0.2
done
