#!/usr/bin/env bash
# crew-push.sh — a member's push, done by the host (#1024 PR 2).
#
# With HOST_MIRROR=1 in the staged fleet.conf, a push never leaves the box by
# git: the box bundles the commits, posts `push` on the bus, and the host
# (fleet-floor/server/floor/hostpush.py, shared/lib/host/push-recv.sh) takes
# the bundle over its own exec, gates it — the secrets gate on exactly what
# the fork lacks, the ready-PR rule, the force rule — and pushes it to the
# member's fork with the member's own pool credential. The bus carries no
# payload; the box opens nothing.
#
# THREE WAYS IN:
#
#   git push [-u] fork <branch>       the usual way: the checkout's fork remote
#                                     has the push URL `crew::<fork>`
#                                     (common/checkout.sh), so git runs this
#                                     script as its remote helper,
#                                     git-remote-crew (in $DUTY_DIR/.gh-shim,
#                                     on PATH with the switch on). --force and
#                                     --force-with-lease work; a deletion and
#                                     a tag do not.
#   crew-push.sh [--force] [--base SHA] [-C DIR] BRANCH [REV]
#                                     REV (default: the local BRANCH, else
#                                     HEAD) to the fork's
#                                     BRANCH; prints `pushed <sha>` or
#                                     `refused <gate>: <reason>` (rc 0 · 1).
#   crew-push.sh --emit NONCE         the host's half: the bundle on stdout
#                                     (rc 3: there is none).
#
# The bundle is refs/crew-push/<nonce> at the commit, less everything the
# box's refs/remotes/origin/* (the host's copy) and refs/remotes/<fork>/*
# hold: the bytes `git push` would send. When the host's copy lacks one of
# those, the host refuses it as `bundle` and this sends again against
# origin alone, once.
#
# A refusal is written to duty.log as a `PUSH BLOCKED check=host-<gate>`
# line. A secret's `PUSH REFUSED` line, the one the sentinel raises, is the
# HOST's to record (floor/hostpush.py record_refusal): a box can neither hide
# it nor count it twice.
#
# The ask says its bundle's size: up to FAST_BYTES (64 MiB, the host's
# pushsched.FAST_BYTES) the host starts it in a fast slot, past it in a long
# one. It waits CREW_PUSH_WAIT_S (1800; at most 7200) for a fast push, and
# HOST_PUSH_LONG_WAIT_S (fleet.conf, 3600; CREW_PUSH_LONG_WAIT_S overrides)
# for a long one, and sends that wait (at least 60) as the ask's wait_s: the
# host's push scheduler (floor/pushsched.py, #1024 PR 3a) admits the push
# only when it can start it within that wait, and refuses it at once
# otherwise (`busy`, `wait`: nothing was pushed), so a push the host makes
# is never reported here as one that did not happen. Past it, the outcome is
# UNKNOWN, and said so. A fast push the host had to move to the long lane
# and could not start there in time is answered `long`: it is asked again
# at once as a long push, with the long wait.
#
# A re-run of the same push re-attaches (N4): each ask is kept as a pending
# record, $DUTY_DIR/push/pending/<sha256 of branch, head, force, base and
# repository> = `<id> <nonce> <sent> <wait>`, until its answer is read or its
# wait (plus 300 s) is over; a run whose tool call was killed and is run
# again waits for the SAME answer, and posts no second ask. Another intent
# for the same head (--force, another base) is another push. One run of a
# push at a time (flock).
set -uo pipefail
export LC_ALL=C
DUTY_DIR="${DUTY_DIR:-$HOME/duty}"
SPOOL="$DUTY_DIR/push"
WAIT_S="${CREW_PUSH_WAIT_S:-1800}"
[[ "$WAIT_S" =~ ^[1-9][0-9]{0,3}$ ]] && [ "$WAIT_S" -le 7200 ] || WAIT_S=1800
# The long wait: the environment's, else the fleet's (the box's staged conf).
LONG_WAIT_S="${CREW_PUSH_LONG_WAIT_S:-$(bash -c 'HOST_PUSH_LONG_WAIT_S=""
  for f in "$1/fleet.defaults.conf" "$1/fleet.conf"; do [ ! -r "$f" ] || source "$f"; done >/dev/null 2>&1
  printf "%s" "${HOST_PUSH_LONG_WAIT_S:-}"' _ "${CONF_DIR:-$DUTY_DIR/conf}" 2>/dev/null </dev/null)}"
[[ "$LONG_WAIT_S" =~ ^[1-9][0-9]{0,3}$ ]] && [ "$LONG_WAIT_S" -le 7200 ] || LONG_WAIT_S=3600
[ "$LONG_WAIT_S" -ge "$WAIT_S" ] || LONG_WAIT_S="$WAIT_S"
FAST_BYTES=$((64 * 1024 * 1024))
SELF="$(readlink -f "${BASH_SOURCE[0]}")"
BIN="$(dirname "$SELF")"

say() { printf 'crew-push: %s\n' "$*" >&2; }

# --- the host's half -----------------------------------------------------------
if [ "${1:-}" = --emit ]; then
  [[ "${2:-}" =~ ^[0-9a-f]{32}$ ]] || { say "'${2:-}' is not a push nonce"; exit 2; }
  [ -f "$SPOOL/$2.bundle" ] || exit 3
  exec cat -- "$SPOOL/$2.bundle"
fi

# record TAG GATE BRANCH REASON — the duty.log line the sentinel reads.
record() {
  local shown="$3"
  if [ -f "$DUTY_DIR/lib/duty-builder.sh" ] && (
      # shellcheck source=shared/lib/duty-builder.sh disable=SC1091
      source "$DUTY_DIR/lib/duty-builder.sh" >/dev/null 2>&1 && _wt_name_secret "$3"); then
    shown="(redacted)"
  fi
  printf '%s %s check=host-%s remote=fork url=crew refs=%s: %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" \
    "$1" "$2" "$shown" "$4" >>"$DUTY_DIR/duty.log" 2>/dev/null || true
}

# make_bundle FILE REF SHA REMOTE — the bundle of SHA under REF, less what
# origin (and REMOTE's tracking refs, when REMOTE is given) hold; an empty
# FILE when there is nothing to send.
make_bundle() {
  local file="$1" ref="$2" sha="$3" remote="$4" n
  local -a pats=(refs/remotes/origin/)
  [ -z "$remote" ] || pats+=("refs/remotes/$remote/")
  git update-ref "$ref" "$sha" || return 1
  n="$({ echo "$sha"; git for-each-ref --format='^%(objectname)' "${pats[@]}"; } | git rev-list --count --stdin 2>/dev/null)" || n=-1 # Decision-path empty fallback: an unreadable count bundles everything below, which the host still verifies.
  if [ "$n" = 0 ]; then
    : >"$file"
  else
    { echo "$ref"; git for-each-ref --format='^%(objectname)' "${pats[@]}"; } \
      | git bundle create -q "$file" --stdin >/dev/null 2>&1 || { git update-ref -d "$ref"; return 1; }
  fi
  git update-ref -d "$ref"
}

# push_one BRANCH SHA FORCE BASE REMOTE — sets OUTCOME (pushed|refused),
# GATE, REASON, PUSHED; rc 0 pushed · 1 refused.
push_one() {
  local branch="$1" sha="$2" force="$3" base="$4" remote="$5" nonce body id reply deadline tries=0 repo
  local pend lk sent wait now rec size wait_s long=false
  OUTCOME=refused GATE=box REASON="" PUSHED=""
  command -v jq >/dev/null || { REASON="jq is required"; return 1; }
  mkdir -p "$SPOOL" || { REASON="no spool directory"; return 1; }
  find "$SPOOL" -mindepth 1 -maxdepth 1 -mmin +120 -delete 2>/dev/null
  mkdir -p "$SPOOL/pending" || { REASON="no spool directory"; return 1; }
  find "$SPOOL/pending" -mindepth 1 -maxdepth 1 -mmin +130 -delete 2>/dev/null
  repo="$(git config --get crew.fork-upstream 2>/dev/null || git config --get crew.mirror-repo 2>/dev/null)" || repo="" # Decision-path empty fallback: the host takes the member's one repository.
  pend="$SPOOL/pending/$(printf '%s\n%s\n%s\n%s\n%s\n' "$branch" "$sha" "$force" "$base" "$repo" | sha256sum | cut -c1-64)"
  # One run of this push at a time: a second waits for the first's answer.
  if command -v flock >/dev/null && exec {lk}>>"$pend.lock"; then
    flock -w "$LONG_WAIT_S" "$lk" || { GATE=busy REASON="another run of this same push held it past ${LONG_WAIT_S}s"; exec {lk}>&-; return 1; }
  fi
  while :; do
    tries=$((tries + 1))
    id="" now="$(date +%s)"
    # The same push, asked before and not yet answered: wait for its answer.
    if [ "$tries" -eq 1 ] && read -r rec nonce sent wait 2>/dev/null <"$pend" \
      && [[ "$rec" =~ ^[A-Za-z0-9._-]{1,128}$ && "$nonce" =~ ^[0-9a-f]{32}$ && "$sent" =~ ^[0-9]{1,12}$ && "$wait" =~ ^[0-9]{1,5}$ ]] \
      && [ "$now" -lt $((sent + wait + 300)) ] \
      && { [ -f "$DUTY_DIR/inbox/new/$rec.reply" ] || [ -f "$SPOOL/$nonce.bundle" ]; }; then
      id="$rec" deadline=$((sent + wait)) wait_s="$wait"
      say "still queued with the host (asked $(( (now - sent) / 60 ))m ago): waiting for the same answer"
    fi
    if [ -z "$id" ]; then
      nonce="$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')"
      if ! make_bundle "$SPOOL/$nonce.bundle" "refs/crew-push/$nonce" "$sha" "$remote"; then
        rm -f "$SPOOL/$nonce.bundle"; REASON="git could not bundle $sha"; return 1
      fi
      size="$(stat -c %s "$SPOOL/$nonce.bundle" 2>/dev/null)" || size=""
      [[ "$size" =~ ^[0-9]{1,15}$ ]] || { rm -f "$SPOOL/$nonce.bundle"; REASON="git's bundle of $sha could not be sized"; return 1; }
      # A big push waits the long lane's wait; a small one the fast lane's.
      wait_s="$WAIT_S"
      [ "$size" -le "$FAST_BYTES" ] && [ "$long" = false ] || wait_s="$LONG_WAIT_S"
      [ "$wait_s" -ge 60 ] || wait_s=60
      body="$(jq -nc --arg b "$branch" --arg h "$sha" --arg base "$base" --argjson f "$force" --arg n "$nonce" --arg r "$repo" \
        --argjson w "$wait_s" --argjson s "$size" --argjson l "$long" \
        '{branch: $b, head: $h, force: $f, nonce: $n, wait_s: $w, size: $s} + (if $l then {long: true} else {} end)
         + (if $base == "" then {} else {base: $base} end) + (if $r == "" then {} else {repo: $r} end)')"
      if ! id="$("$BIN/crew-post.sh" push --body "$body" </dev/null)"; then
        rm -f "$SPOOL/$nonce.bundle"; GATE=box REASON="the push could not be posted to the host"; return 1
      fi
      now="$(date +%s)"
      deadline=$((now + wait_s))
      printf '%s %s %s %s\n' "$id" "$nonce" "$now" "$wait_s" >"$pend.tmp" && mv -f "$pend.tmp" "$pend"
    fi
    reply="$DUTY_DIR/inbox/new/$id.reply"
    while [ ! -f "$reply" ]; do
      if [ "$(date +%s)" -ge "$deadline" ]; then
        rm -f "$SPOOL/$nonce.bundle" "$pend"
        GATE=unknown REASON="the host did not answer within ${wait_s}s (is the floor running?): whether the push landed is unknown. Check the fork (git fetch fork; git log fork/$branch) before pushing again"
        return 1
      fi
      sleep 0.5
    done
    rm -f "$SPOOL/$nonce.bundle" "$pend"
    OUTCOME="$(jq -r '.outcome // "refused"' "$reply" 2>/dev/null)" || OUTCOME=refused
    GATE="$(jq -r '.gate // "bus"' "$reply" 2>/dev/null | tr -cd 'a-z-' | cut -c1-32)"
    REASON="$(jq -r '.reason // ""' "$reply" 2>/dev/null | tr -d '\000-\037' | cut -c1-1500)"
    PUSHED="$(jq -r '.sha // ""' "$reply" 2>/dev/null)"
    mkdir -p "$DUTY_DIR/inbox/cur" && mv -f -- "$reply" "$DUTY_DIR/inbox/cur/" 2>/dev/null
    if [ "$OUTCOME" = pushed ] && [ "$PUSHED" = "$sha" ]; then return 0; fi
    if [ "$OUTCOME" = pushed ]; then
      OUTCOME=refused GATE=unknown
      REASON="the host says it pushed $(tr -cd '0-9a-f' <<<"$PUSHED" | cut -c1-40), not $sha: check the fork (git fetch fork; git log fork/$branch)"
      return 1
    fi
    [ "$OUTCOME" != rejected ] || GATE=bus
    OUTCOME=refused
    # Moved out of the fast lane and not startable there in time: once more,
    # at once, as a long push with the long wait.
    if [ "$GATE" = long ] && [ "$long" = false ]; then
      long=true; say "the host needs the long lane for this push: asking again as a long push"; continue
    fi
    # The host's copy lacks something the fork's tracking refs hold: once more, against origin alone.
    # Once, whatever came before it (a `long` re-ask included): REMOTE emptied is the flag (round 2, N-2).
    if [ "$GATE" = bundle ] && [ -n "$remote" ] && [[ "$REASON" == *"needs commits"* ]]; then
      remote=""; continue
    fi
    return 1
  done
}

# report BRANCH — the outcome said, and recorded when refused.
report() {
  if [ "$OUTCOME" = pushed ]; then say "pushed $PUSHED to the fork's $1 (through the host)"; return 0; fi
  if [ "$GATE" = unknown ]; then say "$REASON"; return 1; fi
  say "refused $GATE: $REASON"
  say "Nothing was pushed; your commits are as they were."
  case "$GATE" in
    box|bus) ;;
    *) record "PUSH BLOCKED" "$GATE" "$1" "$REASON" ;;
  esac
  return 1
}

branch_ok() { [[ "$1" =~ ^[A-Za-z0-9_][A-Za-z0-9._/-]{0,199}$ ]] && git check-ref-format "refs/heads/$1" 2>/dev/null; }

# --- git's remote helper: git-remote-crew REMOTE URL ---------------------------
if [ "$(basename "$0")" = git-remote-crew ]; then
  REMOTE="${1:-}"
  # A remote named by URL alone has no tracking refs to list or to leave out.
  git check-ref-format "refs/remotes/$REMOTE/x" 2>/dev/null && git config --get "remote.$REMOTE.url" >/dev/null 2>&1 || REMOTE="" # Decision-path empty fallback: a remote named by URL has no tracking refs to list or leave out.
  declare -A CAS=()
  batch=()
  while IFS= read -r line; do
    case "$line" in
      capabilities) printf 'push\noption\n\n' ;;
      "option cas "*)
        v="${line#option cas }"; v="${v#\"}"; v="${v%\"}"
        CAS["${v%%:*}"]="${v#*:}"; echo ok ;;
      "option force "*|"option verbosity "*|"option progress "*) echo ok ;;
      option\ *) echo unsupported ;;
      list|"list for-push")
        [ -z "$REMOTE" ] || git for-each-ref --format='%(objectname) %(refname)' "refs/remotes/$REMOTE/" \
          | sed -n "s#^\([0-9a-f]\{40\}\) refs/remotes/$REMOTE/\(.*\)\$#\1 refs/heads/\2#p" | grep -v ' refs/heads/HEAD$'
        echo ;;
      push\ *) batch+=("${line#push }") ;;
      "")
        [ "${#batch[@]}" -gt 0 ] || exit 0
        for spec in "${batch[@]}"; do
          force=false
          case "$spec" in +*) force=true; spec="${spec#+}" ;; esac
          src="${spec%%:*}" dst="${spec#*:}"
          if [ -z "$src" ]; then echo "error $dst deleting a branch through the host is not supported"; continue; fi
          case "$dst" in refs/heads/*) ;; *) echo "error $dst the host pushes branches only"; continue ;; esac
          b="${dst#refs/heads/}"
          branch_ok "$b" || { echo "error $dst not a branch name the host pushes"; continue; }
          sha="$(git rev-parse -q --verify "$src^{commit}" 2>/dev/null)" || { echo "error $dst $src is not a commit"; continue; }
          base="${CAS[$dst]:-}"
          [[ "$base" =~ ^[0-9a-f]{40}$ ]] || base="" # Decision-path empty fallback: a lease that names no commit is no lease; the host reads the fork itself.
          # A lease is a force on the host's word for what the fork holds; an
          # empty one (`--force-with-lease=<ref>:`) says the branch must not exist.
          if [ -n "${CAS[$dst]+set}" ]; then
            force=true
            [ -n "${CAS[$dst]}" ] || base=0000000000000000000000000000000000000000
          fi
          if push_one "$b" "$sha" "$force" "$base" "$REMOTE"; then
            report "$b"; echo "ok $dst"
          else
            report "$b"; echo "error $dst refused $GATE: $(cut -c1-300 <<<"$REASON")"
          fi
        done
        echo
        batch=() ;;
      *) say "unknown helper command: ${line%% *}"; exit 1 ;;
    esac
  done
  exit 0
fi

# --- by hand: crew-push.sh [--force] [--base SHA] [-C DIR] BRANCH [REV] -----------
force=false base=""
while [ $# -gt 0 ]; do
  case "$1" in
    --force|-f) force=true; shift ;;
    --base) [[ "${2:-}" =~ ^[0-9a-f]{40}$ ]] || { say "--base takes a full commit id"; exit 2; }; base="$2"; shift 2 ;;
    -C) cd -- "${2:?}" || exit 2; shift 2 ;;
    --) shift; break ;;
    -*) say "usage: crew-push.sh [--force] [--base SHA] [-C DIR] BRANCH [REV]"; exit 2 ;;
    *) break ;;
  esac
done
branch="${1:-}" rev="${2:-}"
branch_ok "$branch" || { say "'$branch' is not a branch name the host pushes"; exit 2; }
# REV defaults to the local branch of that name, else HEAD.
if [ -z "$rev" ]; then
  if git rev-parse -q --verify "refs/heads/$branch" >/dev/null 2>&1; then rev="refs/heads/$branch"; else rev=HEAD; fi
fi
case "$rev" in -*) say "'$rev' is not a revision"; exit 2 ;; esac
sha="$(git rev-parse -q --verify "$rev^{commit}" 2>/dev/null)" || { say "'$rev' is not a commit here"; exit 2; }
remote=fork
git config --get remote.fork.url >/dev/null 2>&1 || remote="" # Decision-path empty fallback: no fork remote, so no tracking refs to leave out of the bundle.
if push_one "$branch" "$sha" "$force" "$base" "$remote"; then
  report "$branch"
  [ -z "$remote" ] || git update-ref "refs/remotes/fork/$branch" "$sha" 2>/dev/null
  printf 'pushed %s\n' "$sha"
  exit 0
fi
report "$branch"
printf 'refused %s: %s\n' "$GATE" "$REASON"
exit 1
