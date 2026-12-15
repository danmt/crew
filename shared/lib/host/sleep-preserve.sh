#!/usr/bin/env bash
# shared/lib/host/sleep-preserve.sh — RUNS IN THE GUEST. tick_sleep sends it
# (the way crew drain sends fleet-floor/server/probe.sh) to a member it is
# about to deep-sleep whose last stop was not a clean drain (#993 B2).
#
# A deep sleep puts the disk back to the member's `armed` checkpoint, so
# anything only this disk holds must be somewhere else first. The store takes
# the memory (the drain that follows this); this takes the work, everywhere
# git keeps it — the worktrees under ~/duty/trees and the clones under
# ~/duty/work, and in each repository its stash and its local branches:
#
#   uncommitted or untracked changes   the builder's own `_wt_preserve`
#                                      (scratch index, the tree never touched):
#                                      `wip/<branch>`, or `wip/sleep/<repo>-<dir>`
#                                      on a detached checkout
#   a checked-out branch's commits     `wip/sleep-<sha12>/<branch>`
#   no remote ref has
#   detached commits no remote has     `wip/sleep-<sha12>/detached-<dir>`
#   each stash entry no remote has     `wip/sleep-<sha12>/stash-<n>`
#   a local branch checked out         `wip/sleep-<sha12>/<branch>`
#   nowhere, with commits no remote has
#
# Nothing is ever force-pushed: a ref named by its sha is a no-op to push
# again, and the capture's `wip/<branch>` only fast-forwards (it builds on the
# ref it finds) — a push a remote refuses fails the run.
#
# NEVER A SECRET (#993 r2). The capture goes through _wt_preserve's gate, and
# every other push is read by the same gate first (_wt_secret_hits): a new
# secret-shaped path (.env*, .npmrc, keys…) or a token-shaped added line in
# what the push would publish fails the run, naming the path only.
#
# A merge, rebase, cherry-pick or revert in progress cannot be captured
# faithfully: it fails the run, and the member is not slept.
#
# IGNORED FILES ARE NOT PRESERVED: they are what .gitignore says is
# re-derivable (node_modules, build output) or never to be pushed (a local
# .env). What each tree drops is counted per top-level entry and recorded.
#
# Every ref pushed is a line in ~/duty/.sleep-preserved
# ("<iso> <path> <remote> <ref> <sha> <url>"), and every tree's dropped
# ignored files one more ("<iso> <path> ignored <n> <entries…>"); the drain
# carries the file to the store, so it survives the restore. Run under the
# duty lock (waited for, up to 300s): no tick or session runs while the trees
# are read.
#
# SLEEP_PRESERVE_HOLD_S=N (#993 r3): on success the duty lock is NOT let go
# but handed to a holder process of its own, for N seconds, its pid in
# ${TMPDIR:-/tmp}/.crew-stop-hold — the drain that follows reuses that hold,
# and the stop ends it. From the first tree read to the stop, no duty runs.
#
# Prints one line per item acted on and a last line `preserved N`, or
# `FAILED <why>` lines. Exit 0 only when everything that held work is on a
# remote · 1 something could not be preserved (nothing is slept) · 199 the
# duty lock stayed held.
set -uo pipefail
DUTY_DIR="${DUTY_DIR:-$HOME/duty}"
exec 9>>"$DUTY_DIR/.duty.lock" || { echo "FAILED the duty lock could not be opened"; exit 1; }
flock -w "${SLEEP_PRESERVE_LOCK_WAIT_S:-300}" 9 || { echo "FAILED a duty held its lock for ${SLEEP_PRESERVE_LOCK_WAIT_S:-300}s"; exit 199; }
# shellcheck source=shared/lib/common.sh disable=SC1091
source "$DUTY_DIR/lib/common.sh" || { echo "FAILED the engine's common.sh could not be read"; exit 1; }
# shellcheck source=shared/lib/duty-builder.sh disable=SC1091
source "$DUTY_DIR/lib/duty-builder.sh" >/dev/null 2>&1 || true
# A fleet that pushes through the host (#1024 PR 2) has the fork's push URL
# `crew::<fork>`: git needs its helper, git-remote-crew, on PATH, as a duty
# tick has it (load_conf's gh_shim_path). Every push below then goes through
# the host's gate, as the session's do.
[ ! -x "$DUTY_DIR/.gh-shim/git-remote-crew" ] || export PATH="$DUTY_DIR/.gh-shim:$PATH"
for f in _wt_preserve _wt_preserve_remote _wt_secret_hits; do
  declare -F "$f" >/dev/null || { echo "FAILED this engine has no $f to preserve work with"; exit 1; }
done

record="$DUTY_DIR/.sleep-preserved"
n=0 failed=0
note() { # PATH REMOTE REF SHA URL
  printf '%s %s %s %s %s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$1" "$2" "$3" "$4" "$5" >>"$record"
}
fail() { echo "FAILED $*"; failed=$((failed + 1)); }

# push_commit DIR SHA REF WHAT — push SHA (and what it needs) to REF on the
# preserve remote, never forced, once the secrets gate passed.
push_commit() {
  local dir="$1" sha="$2" ref="$3" what="$4" remote url hits hrc
  if ! remote="$(_wt_preserve_remote "$dir")"; then
    fail "$dir: $what and no remote to push it to"; return
  fi
  # Only "clean" (rc 1) pushes: a gate that died is never a pass (#1070 r3).
  hits="$(_wt_secret_hits "$dir" "log:$sha")"; hrc=$?
  if [ "$hrc" -ne 1 ]; then
    [ "$hrc" -eq 0 ] || hits="${hits:+$hits$'\n'}unscanned: the secrets gate did not finish (rc $hrc)"
    fail "$dir: $what, but it holds secret-shaped content ($(paste -sd';' - <<<"$hits")) — NOT pushed ($ref)"; return
  fi
  url="$(git -C "$dir" remote get-url "$remote" 2>/dev/null || echo '?')"
  if git -C "$dir" push -q "$remote" "$sha:refs/heads/$ref" 2>/dev/null; then
    note "$dir" "$remote" "$ref" "$sha" "$url"
    echo "preserved $dir -> $remote $ref $sha ($what)"
    n=$((n + 1))
  else
    fail "$dir: $what could not be pushed ($ref; a remote ref that went elsewhere is never forced)"
  fi
}

# unpushed DIR REV — the newest commit of REV no remote ref has, or nothing.
unpushed() { git -C "$1" rev-list -1 "$2" --not --remotes 2>/dev/null; }

# ignored_note DIR — what the restore drops with the tree: its ignored files,
# counted per top-level entry, recorded and said.
ignored_note() {
  local dir="$1" list count top
  list="$(git -C "$dir" ls-files -o -i --exclude-standard --directory 2>/dev/null)" || return 0
  [ -n "$list" ] || return 0
  count="$(grep -c . <<<"$list")"
  top="$(cut -d/ -f1 <<<"$list" | sort | uniq -c | sort -rn | awk 'NR<=10{ printf "%s%s(%d)", (NR>1?",":""), $2, $1 } END { if (NR > 10) printf ",+%d more", NR - 10 }')"
  printf '%s %s ignored %s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$dir" "$count" "$top" >>"$record"
  echo "dropped $dir: $count ignored entr$([ "$count" -eq 1 ] && echo y || echo ies), not preserved ($top)"
}

declare -A seen_repo=()
for wt in "$DUTY_DIR"/trees/*/* "$DUTY_DIR"/work/*; do
  [ -e "$wt/.git" ] || continue
  repo_dir="${wt%/*}"; repo_dir="${repo_dir##*/}"
  # Fails closed: a repo whose common dir cannot be read would have its stash
  # and loose branches go unchecked, so the run fails rather than skip them.
  if ! common="$(cd "$wt" 2>/dev/null && cd "$(git rev-parse --git-common-dir 2>/dev/null)" 2>/dev/null && pwd -P)" || [ -z "$common" ]; then
    fail "$wt: its repository could not be read (git common dir) — its stash and branches cannot be checked"; continue
  fi
  seen_repo[$common]="$wt"
  op=""
  for o in MERGE_HEAD rebase-merge rebase-apply CHERRY_PICK_HEAD REVERT_HEAD; do
    if (cd "$wt" 2>/dev/null && p="$(git rev-parse --git-path "$o" 2>/dev/null)" && [ -e "$p" ]); then op="$o"; break; fi
  done
  if [ -n "$op" ]; then
    fail "$wt: a git operation is in progress ($op) — finish or abort it; it is not captured half-way"; continue
  fi
  if ! st="$(git -C "$wt" status --porcelain 2>/dev/null)"; then
    fail "$wt: git status could not read it"; continue
  fi
  ignored_note "$wt"
  branch="$(git -C "$wt" symbolic-ref -q --short HEAD 2>/dev/null || true)"
  if [ -n "$st" ]; then
    # The capture's parent chain carries HEAD's own unpushed commits too.
    name="${branch:-sleep/$repo_dir-${wt##*/}}"
    prc=0; errf="$(mktemp)"
    out="$(_wt_preserve "$wt" "$name" 2>"$errf")" || prc=$?
    secret="$(sed -n 's/^secret: //p' "$errf" | head -1)"; rm -f "$errf"
    if [ "$prc" -eq 0 ]; then
      read -r remote ref sha url _ <<<"$out"
      note "$wt" "$remote" "$ref" "$sha" "$url"
      echo "preserved $wt -> $remote $ref $sha (uncommitted work)"
      n=$((n + 1))
    elif [ "$prc" -eq 3 ]; then
      fail "$wt: its uncommitted work holds secret-shaped content ($secret) — NOT pushed (wip/$name)"
    else
      fail "$wt: its uncommitted work could not be pushed (wip/$name)"
    fi
    continue
  fi
  if ! git -C "$wt" rev-parse -q --verify HEAD >/dev/null 2>&1; then continue; fi
  if ! ahead="$(git -C "$wt" rev-list -1 HEAD --not --remotes 2>/dev/null)"; then
    fail "$wt: could not tell whether its HEAD has unpushed commits"; continue
  fi
  [ -n "$ahead" ] || continue
  sha="$(git -C "$wt" rev-parse HEAD 2>/dev/null)"
  if [ -n "$branch" ]; then
    push_commit "$wt" "$sha" "wip/sleep-${sha:0:12}/$branch" "$branch has unpushed commits"
  else
    push_commit "$wt" "$sha" "wip/sleep-${sha:0:12}/detached-${wt##*/}" "its detached HEAD has commits no remote has"
  fi
done

# Per repository: its stash, and its local branches no worktree holds.
for common in "${!seen_repo[@]}"; do
  wt="${seen_repo[$common]}"
  i=0
  while read -r sha; do
    [ -n "$sha" ] || continue
    if [ -n "$(unpushed "$wt" "$sha")" ]; then
      push_commit "$wt" "$sha" "wip/sleep-${sha:0:12}/stash-$i" "stash@{$i} holds work no remote has"
    fi
    i=$((i + 1))
  done < <(git -C "$wt" log -g --format=%H refs/stash 2>/dev/null)
  while read -r b where; do
    { [ -n "$b" ] && [ -z "${where:-}" ]; } || continue
    sha="$(git -C "$wt" rev-parse -q --verify "refs/heads/$b" 2>/dev/null)" || continue
    [ -n "$(unpushed "$wt" "$sha")" ] || continue
    push_commit "$wt" "$sha" "wip/sleep-${sha:0:12}/$b" "local branch $b (checked out nowhere) has commits no remote has"
  done < <(git -C "$wt" for-each-ref --format='%(refname:short) %(worktreepath)' refs/heads 2>/dev/null)
done
[ "$failed" -eq 0 ] || exit 1
if [ -n "${SLEEP_PRESERVE_HOLD_S:-}" ]; then
  # The lock lives on in the holder: it inherits fd 9, the open lock.
  hold="${TMPDIR:-/tmp}/.crew-stop-hold"
  # Any pidfile here is stale: this run holds the lock, so no holder does.
  rm -f "$hold"
  # shellcheck disable=SC2016  # $$ is the holder's own pid
  setsid sh -c 'echo $$ >"$1"; exec sleep "$2"' _ "$hold" "$SLEEP_PRESERVE_HOLD_S" </dev/null >/dev/null 2>&1 &
  for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$hold" ] && break; sleep 0.2; done
  [ -s "$hold" ] || { echo "FAILED the duty lock could not be handed on to the drain"; exit 1; }
fi
echo "preserved $n"
