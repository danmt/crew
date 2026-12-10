#!/usr/bin/env bash
# shared/lib/host/sleep-preserve.sh — RUNS IN THE GUEST. tick_sleep sends it
# (the way crew drain sends fleet-floor/server/probe.sh) to a member it is
# about to deep-sleep whose last stop was not a clean drain (#993 B2).
#
# A deep sleep puts the disk back to the member's `armed` checkpoint, so
# anything only this disk holds must be somewhere else first. The store takes
# the memory (the drain that follows this); this takes the work: every
# worktree under ~/duty/trees holding uncommitted or untracked changes, or a
# branch with commits no remote has.
#
# - Uncommitted work is pushed by the builder's own `_wt_preserve` (scratch
#   index, the tree never touched) as `wip/<branch>`; a detached checkout (a
#   review's) as `wip/sleep/<repo>-<dir>`.
# - Commits on a branch no remote ref has are pushed as
#   `wip/sleep-<sha12>/<branch>`: one ref per commit, so nothing is ever
#   force-pushed and a retry is a no-op.
# - A merge, rebase, cherry-pick or revert in progress cannot be captured
#   faithfully: it fails the run, and the member is not slept.
#
# Every ref pushed is a line in ~/duty/.sleep-preserved
# ("<iso> <path> <remote> <ref> <sha> <url>"), which the drain carries to the
# store, so it survives the restore. Run under the duty lock (waited for, up
# to 300s): no tick or session runs while the trees are read.
#
# Prints one line per tree acted on and a last line `preserved N`, or
# `FAILED <why>` lines. Exit 0 only when every tree that held work is on a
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
if ! declare -F _wt_preserve >/dev/null || ! declare -F _wt_preserve_remote >/dev/null; then
  echo "FAILED this engine has no _wt_preserve to push uncommitted work with"; exit 1
fi

record="$DUTY_DIR/.sleep-preserved"
n=0 failed=0
note() { # PATH REMOTE REF SHA URL
  printf '%s %s %s %s %s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$1" "$2" "$3" "$4" "$5" >>"$record"
}
for wt in "$DUTY_DIR"/trees/*/*; do
  [ -e "$wt/.git" ] || continue
  repo_dir="${wt%/*}"; repo_dir="${repo_dir##*/}"
  op=""
  for o in MERGE_HEAD rebase-merge rebase-apply CHERRY_PICK_HEAD REVERT_HEAD; do
    if (cd "$wt" 2>/dev/null && p="$(git rev-parse --git-path "$o" 2>/dev/null)" && [ -e "$p" ]); then op="$o"; break; fi
  done
  if [ -n "$op" ]; then
    echo "FAILED $wt: a git operation is in progress ($op) — finish or abort it; it is not captured half-way"
    failed=$((failed + 1)); continue
  fi
  if ! st="$(git -C "$wt" status --porcelain 2>/dev/null)"; then
    echo "FAILED $wt: git status could not read it"; failed=$((failed + 1)); continue
  fi
  branch="$(git -C "$wt" symbolic-ref -q --short HEAD 2>/dev/null || true)"
  if [ -n "$st" ]; then
    name="${branch:-sleep/$repo_dir-${wt##*/}}"
    if out="$(_wt_preserve "$wt" "$name")"; then
      read -r remote ref sha url _ <<<"$out"
      note "$wt" "$remote" "$ref" "$sha" "$url"
      echo "preserved $wt -> $remote $ref $sha (uncommitted work)"
      n=$((n + 1))
    else
      echo "FAILED $wt: its uncommitted work could not be pushed (wip/$name)"
      failed=$((failed + 1))
    fi
    continue
  fi
  [ -n "$branch" ] || continue
  if ! ahead="$(git -C "$wt" rev-list -1 HEAD --not --remotes 2>/dev/null)"; then
    echo "FAILED $wt: could not tell whether $branch has unpushed commits"; failed=$((failed + 1)); continue
  fi
  [ -n "$ahead" ] || continue
  if ! remote="$(_wt_preserve_remote "$wt")"; then
    echo "FAILED $wt: $branch has unpushed commits and no remote to push them to"; failed=$((failed + 1)); continue
  fi
  sha="$(git -C "$wt" rev-parse HEAD 2>/dev/null)"
  ref="wip/sleep-${sha:0:12}/$branch"
  url="$(git -C "$wt" remote get-url "$remote" 2>/dev/null || echo '?')"
  if git -C "$wt" push -q "$remote" "HEAD:refs/heads/$ref" 2>/dev/null; then
    note "$wt" "$remote" "$ref" "$sha" "$url"
    echo "preserved $wt -> $remote $ref $sha (unpushed commits)"
    n=$((n + 1))
  else
    echo "FAILED $wt: $branch's unpushed commits could not be pushed ($ref)"
    failed=$((failed + 1))
  fi
done
[ "$failed" -eq 0 ] || exit 1
echo "preserved $n"
