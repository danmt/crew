#!/usr/bin/env bash
# shared/lib/host/push-recv.sh — the host's half of a member's push (#1024 PR 2).
#
# Run by the floor (fleet-floor/server/floor/hostpush.py), never by a box,
# with arguments the host resolved or validated itself:
#
#   push-recv.sh MIRROR WORK BUNDLE BOX ID UPSTREAM FORK DEFAULT BRANCH HEAD BASE FORCE SIZE
#
#   MIRROR   this fleet's copy of UPSTREAM ($HOST_STATE_DIR/mirrors/<fleet>/…)
#   WORK     a scratch directory of this push's own (the floor removes it)
#   BUNDLE   the box's bundle, in WORK; SIZE its bytes (0: nothing was sent)
#   BOX ID   the sender (the stream it came up) and its message id
#   FORK     the member's fork, resolved on the host with its credential;
#            DEFAULT the fork's default branch
#   BRANCH   the branch to update; HEAD the commit the box says it is at
#   BASE     the fork's tip the box last saw, or `-`; FORCE 1 to allow a
#            non-fast-forward
#
# The environment carries the member's pool token (CREW_PUSH_TOKEN, GH_TOKEN),
# the fleet's PUSH_GATE_ALLOW_NAMES and CREW_PUSH_GITHUB (https://github.com;
# a suite points it at a directory of bare repositories), and the caps:
# CREW_PUSH_MAX_OBJECT (one object, expanded; 100 MiB, GitHub's own file
# limit), CREW_PUSH_MAX_EXPANDED (every object, expanded; 512 MiB),
# CREW_PUSH_MAX_OBJECTS (1000000), CREW_PUSH_MEM_MB (2048: the address
# space every git step and the gate get, `ulimit -v`; the floor also runs
# this whole script in a memory-capped scope where it can), and on the disk
# CREW_PUSH_MAX_BYTES (the bundle's pack once fetched, 512 MiB) and
# CREW_PUSH_GATE_DISK (each file of the secrets gate's scratch, 256 MiB),
# both `ulimit -f`. Running out of memory, or past a disk cap, is `refused
# size`, whichever step it was.
#
# IN ORDER, every step under a deadline, nothing written to the copy:
#   1. a scratch bare clone of MIRROR (local: its packs hardlinked), taken
#      under the copy's lock held shared, so a fetch or a repack waits for it;
#   2. the fork's branch tips listed (ls-remote), and BRANCH alone fetched
#      into refs/crew-push/fork/BRANCH, as the member: never every branch of
#      the fork (round 2, M-C); a prerequisite the copy lacks is fetched
#      from the fork by its id (at most 64), nothing more. Both fetches
#      together write at most CREW_PUSH_MAX_FETCH bytes (512 MiB: `ulimit
#      -f` on the one pack each writes; past it, `refused size`);
#   3. the bundle's header read — v2 or v3, sha1, no filter, exactly one
#      head `<HEAD> refs/crew-push/<hex>` — then, before git reads the pack,
#      every object's size as git would expand it (bundle-scan.py: one object
#      past CREW_PUSH_MAX_OBJECT, or all of them past CREW_PUSH_MAX_EXPANDED,
#      is `refused size`), then `git bundle verify` (every
#      prerequisite present) and a fetch of that one head, every object
#      fsck'd, into the quarantine ref refs/crew-push/q/<BOX>/<ID>;
#   4. the force rule: a push that is not a fast-forward of the fork's
#      branch only with FORCE, and then only if BASE (when given) is what the
#      fork holds; never to the fork's default branch;
#   5. the secrets gate, #1006's _wt_push_gate_hits, on everything the fork
#      and the upstream (this copy, through url.insteadOf) do not hold: the
#      fork as a local view of the tips step 2 listed that this scratch
#      holds. A commit fetched by id is never in that view on its own:
#      GitHub serves an id from the whole fork network (another fork, a
#      commit a force-push left dangling), so its being there is the box's
#      word, and the gate reads it (round 3, M1). First, a budget of the
#      bytes the gate would read: each commit, and both sides of every file
#      and directory it changes, as git diffs them (CREW_PUSH_GATE_BYTES,
#      1 GiB; past it, or a step of it failing, `refused unscanned`). The
#      gate's time is what is left of the run's deadline (the floor's
#      CREW_PUSH_DEADLINE_S) less CREW_PUSH_GATE_TAIL_S (30) for the steps
#      after it; past it, `refused unscanned` as too large or slow to scan,
#      or `refused time` under the reserve's cap (CREW_PUSH_CAPPED: the
#      floor queues it again, #1070 r4).
#      Only the gate's "clean" passes: a gate that died, or could not
#      finish, refuses (#1070 r3);
#   6. the ready-PR rule, #981's ready-push-check.sh, reading GitHub as the
#      member;
#   7. the push, with a lease on the fork's branch as step 2 read it; WORK/
#      pushing is written first, so a run killed from here on is "unknown,
#      check the fork" to the floor, never "nothing was pushed"; a push
#      that fails without GitHub refusing its branch (its step's deadline,
#      a dropped connection) is `refused unknown` too.
#
# Its last line on stdout is the verdict: `pushed <HEAD>` or
# `refused <gate>: <reason>` (exit 0 either way); a reason never carries a
# secret, only what the gate names, and only printable ASCII (a file name
# with a carriage return in it never makes a second line). Anything else is
# a host failure.
set -uo pipefail
export LC_ALL=C GIT_TERMINAL_PROMPT=0 GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null
SELF="$(readlink -f "${BASH_SOURCE[0]}")"
LIB="$(dirname "$(dirname "$SELF")")"
BIN="$(dirname "$LIB")/bin"
ZERO=0000000000000000000000000000000000000000
STEP_S="${CREW_PUSH_STEP_S:-300}"
[[ "$STEP_S" =~ ^[1-9][0-9]{0,4}$ ]] || STEP_S=300
cap() { if [[ "${!1:-}" =~ ^[1-9][0-9]{0,11}$ ]]; then printf '%s\n' "${!1}"; else printf '%s\n' "$2"; fi; }
MAX_OBJECT="$(cap CREW_PUSH_MAX_OBJECT 104857600)"
MAX_EXPANDED="$(cap CREW_PUSH_MAX_EXPANDED 536870912)"
MAX_OBJECTS="$(cap CREW_PUSH_MAX_OBJECTS 1000000)"
MEM_MB="$(cap CREW_PUSH_MEM_MB 2048)"
GATE_BYTES="$(cap CREW_PUSH_GATE_BYTES 1073741824)"
GATE_DISK="$(cap CREW_PUSH_GATE_DISK 268435456)"
# The run's deadline, the floor's (hostpush.run_deadline): the gate's time
# is what is left of it less GATE_TAIL_S (step 5).
DEADLINE_S="$(cap CREW_PUSH_DEADLINE_S 600)"
# A run the floor's reserved worker caps (it kills it sooner than DEADLINE_S):
# a gate out of time there is the cap's, `refused time`, which the floor
# queues again for a regular worker, never the box's `unscanned` (#1070 r4, N1).
CAPPED=0
[ "${CREW_PUSH_CAPPED:-}" != 1 ] || CAPPED=1
GATE_TAIL_S="$(cap CREW_PUSH_GATE_TAIL_S 30)"
FETCH_BYTES="$(cap CREW_PUSH_MAX_FETCH 536870912)"
BUNDLE_BYTES="$(cap CREW_PUSH_MAX_BYTES 536870912)"
SCAN="$LIB/host/bundle-scan.py"
# A suite's stand-in scanner (the host's environment only; never the box's).
[ -z "${CREW_PUSH_SCAN:-}" ] || SCAN="$CREW_PUSH_SCAN"
ERRLOG=""
# What a step that ran out of memory says: git's malloc and mmap, bash's, Python's.
OOM_RE='out of memory|cannot allocate memory|malloc failed|xmalloc|memoryerror'

# refuse GATE REASON — the verdict, its reason printable ASCII only; a step
# that ran out of memory makes any refusal `size`.
refuse() {
  local gate="$1" why="$2"
  if [ "$gate" != size ] && [ -n "$ERRLOG" ] && grep -qiE "$OOM_RE" "$ERRLOG" 2>/dev/null; then
    gate=size why="the push ran out of the memory the host gives it (${MEM_MB} MiB): it holds objects too big to check"
  fi
  why="$(printf '%s' "$why" | tr -c ' -~' '?' | cut -c1-2000)"
  printf 'refused %s: %s\n' "$gate" "$why"
  exit 0
}
[ "$#" -eq 13 ] || refuse host "push-recv.sh takes 13 arguments"
MIRROR="$1" WORK="$2" BUNDLE="$3" BOX="$4" ID="$5" UPSTREAM="$6" FORK="$7" DEFAULT="$8"
BRANCH="$9" HEAD="${10}" BASE="${11}" FORCE="${12}" SIZE="${13}"
GITHUB="${CREW_PUSH_GITHUB:-https://github.com}"

# Every argument again, as the floor checked it: nothing reaches git that
# could be read as a flag, a ref expression or a path of the box's choosing.
re_repo='^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$'
branch_ok() {
  [[ "$1" =~ ^[A-Za-z0-9_][A-Za-z0-9._/-]{0,199}$ ]] && [ "$1" != HEAD ] \
    && git check-ref-format "refs/heads/$1" 2>/dev/null
}
[[ "$UPSTREAM" =~ $re_repo && "$FORK" =~ $re_repo ]] || refuse host "a repository name is not OWNER/NAME"
[[ "$BOX" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$ && "$ID" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$ ]] \
  || refuse host "the box or the message id is not a name"
[[ "$HEAD" =~ ^[0-9a-f]{40}$ ]] || refuse host "head is not a full commit id"
[[ "$BASE" = - || "$BASE" =~ ^[0-9a-f]{40}$ ]] || refuse host "base is not a full commit id"
[[ "$FORCE" = 0 || "$FORCE" = 1 ]] || refuse host "force is 0 or 1"
[[ "$SIZE" =~ ^[0-9]{1,12}$ ]] || refuse host "size is not a number"
branch_ok "$BRANCH" || refuse branch "'$BRANCH' is not a branch name this host pushes"
branch_ok "$DEFAULT" || refuse host "the fork's default branch is not a branch name"
[ "$BRANCH" != "$DEFAULT" ] || refuse branch "$DEFAULT is the fork's default branch; push a branch of your own"
if [ ! -f "$MIRROR/HEAD" ] || [ ! -d "$WORK" ] || [ ! -f "$BUNDLE" ]; then refuse host "the host's copy, scratch or bundle is missing"; fi
case "$MIRROR$WORK$BUNDLE" in *$'\n'*) refuse host "a host path holds a newline" ;; esac
# Every step's stderr, for the host's log and the memory check; never the box's.
ERRLOG="$WORK/recv.err"
exec 2>>"$ERRLOG"
export MALLOC_ARENA_MAX=2

# The member's credential reaches git through a helper reading it from the
# environment: never argv, never a file. No hook runs, every object fetched
# is checked, no ext:: transport.
# shellcheck disable=SC2016 # the helper expands it, in git's child
git_env=(credential.helper ''
  credential.helper '!f() { test "$1" = get || exit 0; echo username=x-access-token; echo "password=$CREW_PUSH_TOKEN"; }; f'
  core.hooksPath /dev/null transfer.fsckObjects true fetch.fsckObjects true
  protocol.ext.allow never gc.auto 0 maintenance.auto false core.logAllRefUpdates false
  core.bigFileThreshold 8m core.packedGitWindowSize 32m core.packedGitLimit 512m
  core.deltaBaseCacheLimit 32m pack.threads 2)
export GIT_CONFIG_COUNT=$(( ${#git_env[@]} / 2 ))
for ((i = 0; i < ${#git_env[@]}; i += 2)); do
  export "GIT_CONFIG_KEY_$((i / 2))=${git_env[i]}" "GIT_CONFIG_VALUE_$((i / 2))=${git_env[i + 1]}"
done
# step CMD… — under the step's deadline and the memory cap.
# A hard limit already lower than the cap is a cap too.
memcap() { ulimit -v $((MEM_MB * 1024)) 2>/dev/null || [ "$(ulimit -v)" != unlimited ]; }
step() { ( memcap || exit 125; exec timeout -k 5 "$STEP_S" "$@" ) </dev/null; }

R="$WORK/r.git"
Q="refs/crew-push/q/$BOX/$ID"
FORK_URL="$GITHUB/$FORK.git"

# 1. The scratch clone, never the copy.
( flock -s -w 300 9 || exit 1
  step git clone -q --bare --local "$MIRROR" "$R" >/dev/null
) 9>"$MIRROR.lock" || refuse host "the host could not take a scratch clone of its copy of $UPSTREAM"
git -C "$R" config --remove-section remote.origin 2>/dev/null
if ! git -C "$R" config crew.fork-upstream "$UPSTREAM" \
  || ! git -C "$R" config "url.$MIRROR.insteadOf" "https://github.com/$UPSTREAM.git"; then
  refuse host "the scratch clone could not be configured"
fi

# 2. What the fork holds, read as the member: its tips, and BRANCH's objects alone.
step git -C "$R" ls-remote --heads "$FORK_URL" >"$WORK/fork.tips" \
  || refuse fork "the host could not read $FORK as its owner"
# fetch WHAT REFSPEC… — a fetch from the fork into the scratch, under the
# step's deadline and memory cap, its one pack (fetch.unpackLimit=1: never
# loose objects) at most what is left of FETCH_BYTES (`ulimit -f`; round 3,
# M2). Past it, `refused size`; any other failure is the caller's to judge.
fetched=0
fetch() {
  local what="$1" left kib b0 b1 rc; shift
  left=$((FETCH_BYTES - fetched))
  [ "$left" -gt 0 ] || refuse size "fetching $what from $FORK would write more than $((FETCH_BYTES >> 20)) MiB on the host, the most a push may fetch"
  kib=$(( (left + 1023) / 1024 ))
  b0="$(du -sb "$R/objects" 2>/dev/null | cut -f1)"
  ( memcap || exit 125
    ulimit -f "$kib" 2>/dev/null || [ "$(ulimit -f)" != unlimited ] || exit 125
    exec timeout -k 5 "$STEP_S" git -C "$R" -c fetch.unpackLimit=1 fetch -q --no-tags --no-write-fetch-head "$FORK_URL" "$@"
  ) </dev/null >/dev/null
  rc=$?
  b1="$(du -sb "$R/objects" 2>/dev/null | cut -f1)"
  [[ "$b0" =~ ^[0-9]+$ && "$b1" =~ ^[0-9]+$ ]] || refuse host "the host could not measure its scratch"
  fetched=$((fetched + b1 - b0))
  if [ "$rc" -ne 0 ] && [ -n "$(find "$R/objects/pack" -maxdepth 1 -name 'tmp_pack_*' -size "+$((kib - 1))k" 2>/dev/null)" ]; then
    refuse size "fetching $what from $FORK would write more than $((FETCH_BYTES >> 20)) MiB on the host, the most a push may fetch"
  fi
  find "$R/objects/pack" -maxdepth 1 -name 'tmp_pack_*' -delete 2>/dev/null
  return "$rc"
}
if awk -v r="refs/heads/$BRANCH" '$2 == r { f = 1 } END { exit !f }' "$WORK/fork.tips"; then
  fetch "its $BRANCH" "+refs/heads/$BRANCH:refs/crew-push/fork/$BRANCH" \
    || refuse fork "the host could not read $FORK's $BRANCH as its owner"
fi

# 3. The bundle: its header, every prerequisite, every object.
# Commits the push names that the copy lacks are fetched from the fork by
# id, those alone (never all its branches). They are only what the bundle
# builds on: the gate still reads them, whoever served them (step 5).
need() { # SHA… — fetch from the fork the commits named that the scratch lacks
  local s want=()
  for s in "$@"; do git -C "$R" cat-file -e "$s^{commit}" 2>/dev/null || want+=("$s"); done
  [ "${#want[@]}" -gt 0 ] || return 0
  [ "${#want[@]}" -le 64 ] || refuse bundle "the bundle needs commits the host's copy lacks, ${#want[@]} of them, past the 64 the host fetches from $FORK (push again; crew-push resends against the copy alone)"
  fetch "the commits the push builds on" "${want[@]}" || return 0
}
if [ "$SIZE" -eq 0 ]; then
  need "$HEAD"
  [ "$(git -C "$R" cat-file -t "$HEAD" 2>/dev/null)" = commit ] \
    || refuse bundle "nothing was sent, and neither the host's copy nor the fork holds commit $HEAD"
  git -C "$R" update-ref "$Q" "$HEAD" || refuse host "the quarantine ref could not be set"
else
  hdr="$(head -c 1048576 -- "$BUNDLE" | awk 'NR == 1 { print; next } /^$/ { ok = 1; exit } { print } END { if (!ok) print "#no-end" }')"
  case "$(head -1 <<<"$hdr")" in "# v2 git bundle"|"# v3 git bundle") ;; *) refuse bundle "not a git bundle (v2 or v3)" ;; esac
  heads=0 hdref="" prereq=0 prereqs=()
  while IFS= read -r line; do
    case "$line" in
      "@object-format=sha1") ;;
      @*) refuse bundle "the bundle declares ${line%%=*}, which this host does not take" ;;
      -*) [[ "$line" =~ ^-[0-9a-f]{40}( |$) ]] || refuse bundle "a malformed prerequisite"; prereq=$((prereq + 1)); prereqs+=("${line:1:40}") ;;
      *) [[ "$line" =~ ^([0-9a-f]{40})\ (refs/crew-push/[0-9a-f]{32})$ ]] || refuse bundle "the bundle holds a ref other than its one push"
         [ "${BASH_REMATCH[1]}" = "$HEAD" ] || refuse bundle "the bundle's head is not $HEAD"
         hdref="${BASH_REMATCH[2]}"; heads=$((heads + 1)) ;;
    esac
  done < <(tail -n +2 <<<"$hdr")
  [ "$heads" -eq 1 ] || refuse bundle "the bundle holds $heads heads, not one"
  [ "$prereq" -le 20000 ] || refuse bundle "the bundle names $prereq prerequisites"
  # Before git reads a byte of the pack: how big each object is, expanded.
  why="$(step python3 -I "$SCAN" "$BUNDLE" "$MAX_OBJECT" "$MAX_EXPANDED" "$MAX_OBJECTS")"
  case $? in
    0) ;;
    1) refuse size "$why" ;;
    2) refuse bundle "$why" ;;
    *) refuse size "the host could not read the bundle's objects within its time and memory" ;;
  esac
  need "${prereqs[@]}"
  step git -C "$R" bundle verify -q "$BUNDLE" >/dev/null \
    || refuse bundle "the bundle needs commits neither the host's copy nor $FORK holds (push again; crew-push resends against the copy alone)"
  # Its one pack, at most CREW_PUSH_MAX_BYTES (`ulimit -f`): index-pack
  # --fix-thin appends every delta base the bundle names, whole, so a few
  # bytes of deltas against big blobs of the copy would write as much again
  # (round 4, L2). Past it, `refused size`.
  kib=$(( (BUNDLE_BYTES + 1023) / 1024 ))
  if ! ( memcap || exit 125
         ulimit -f "$kib" 2>/dev/null || [ "$(ulimit -f)" != unlimited ] || exit 125
         exec timeout -k 5 "$STEP_S" git -C "$R" fetch -q --no-tags --no-write-fetch-head "$BUNDLE" "+$hdref:$Q"
       ) </dev/null >/dev/null; then
    if [ -n "$(find "$R/objects/pack" -maxdepth 1 -name 'tmp_pack_*' -size "+$((kib - 1))k" 2>/dev/null)" ]; then
      refuse size "the bundle's objects, their delta bases appended, would write more than $((BUNDLE_BYTES >> 20)) MiB on the host, the most a push may send"
    fi
    refuse bundle "the bundle's objects did not verify"
  fi
fi
[ "$(git -C "$R" rev-parse -q --verify "$Q^{commit}" 2>/dev/null)" = "$HEAD" ] \
  || refuse bundle "the quarantined head is not commit $HEAD"

# 4. The force rule, against the fork as step 2 read it.
old="$(git -C "$R" rev-parse -q --verify "refs/crew-push/fork/$BRANCH" 2>/dev/null)" || old="" # Decision-path empty fallback: a branch the fork lacks is a new one, pushed with a lease that it stays absent.
[ "$old" != "$HEAD" ] || { printf 'pushed %s\n' "$HEAD"; exit 0; }
if [ -n "$old" ] && ! git -C "$R" merge-base --is-ancestor "$old" "$HEAD" 2>/dev/null; then
  [ "$FORCE" = 1 ] || refuse non-fast-forward "$FORK's $BRANCH is at ${old:0:12}, which $HEAD does not contain: fetch and rebase, or push with --force"
fi
# A forced push's lease (BASE; the zero id: the branch must not exist) holds
# against the fork as read here, fast-forward or not.
if [ "$FORCE" = 1 ] && [ "$BASE" != - ] && [ "$BASE" != "${old:-$ZERO}" ]; then
  at="${old:0:12}"
  refuse stale "$FORK's $BRANCH is at ${at:-nothing}, not ${BASE:0:12} as you last saw it: fetch, look, then push again"
fi

# 5. The secrets gate, on what the fork and the upstream do not hold. The
# fork, as the gate reads it: a local view (this scratch's objects) of the
# tips step 2 listed that the scratch holds. A commit need() fetched counts
# only when it IS one of those tips (ls-remote read it from the fork itself);
# one inside the fork's history, or anywhere else in its network, is read.
V="$WORK/fork-view.git"
if ! git init -q --bare "$V" || ! printf '%s\n' "$R/objects" >"$V/objects/info/alternates"; then
  refuse host "the host could not set up its view of $FORK"
fi
awk '$1 ~ /^[0-9a-f]{40}$/ && $2 ~ /^refs\/heads\// { print $1 }' "$WORK/fork.tips" | head -n 20000 | sort -u \
  | git -C "$R" cat-file --batch-check='%(objectname) %(objecttype)' \
  | awk '$2 == "commit" { printf "create refs/heads/t%d %s\n", NR, $1 }' | git -C "$V" update-ref --stdin \
  || refuse host "the host could not set up its view of $FORK"
# The budget: every commit the gate would read (its message too), and both
# sides of every file and directory each one changes, as git diffs them,
# counted before it reads one. Fail-closed: a step of it that fails, or an
# object it cannot size, is `refused unscanned` (round 3).
{ printf '%s\n' "$Q"; git -C "$V" for-each-ref --format='^%(objectname)' refs/heads/; } >"$WORK/gate.revs"
# shellcheck disable=SC2016 # the program's own arguments, expanded by its bash
read_bytes="$(step bash -c 'set -o pipefail
  git -C "$1" log --stdin --no-renames --diff-merges=first-parent --format=%H --raw -t --no-abbrev \
    --not --exclude="refs/crew-push/q/*" --all <"$2" \
  | awk "length(\$0) == 40 && \$0 ~ /^[0-9a-f]+\$/ { print; next } /^:/ { if (\$3 !~ /^0+\$/) print \$3; if (\$4 !~ /^0+\$/) print \$4 }" \
  | git -C "$1" cat-file --batch-check="%(objectsize)" \
  | awk -v cap="$3" "\$1 !~ /^[0-9]+\$/ { bad = 1; exit } { s += \$1; if (s > cap + 0) exit } END { if (bad) print \"unsized\"; else print s + 0 }"' _ "$R" "$WORK/gate.revs" "$GATE_BYTES")"
budget_rc=$?
# Past the budget first: stopping there ends the steps before it with SIGPIPE.
if [[ "$read_bytes" =~ ^[0-9]+$ ]] && [ "$read_bytes" -gt "$GATE_BYTES" ]; then
  refuse unscanned "the secrets gate would read more than $((GATE_BYTES >> 20)) MiB for this push (each commit, and each file it changes, as git diffs it): push fewer or smaller changes at once"
fi
[ "$budget_rc" -eq 0 ] || refuse unscanned "the host could not count what its secrets gate would read"
[[ "$read_bytes" =~ ^[0-9]+$ ]] || refuse unscanned "the host could not count what its secrets gate would read"
# The gate's own scratch (its TMPDIR, its stderr, a fetch of the upstream)
# is at most CREW_PUSH_GATE_DISK a file (`ulimit -f`), and a write past it
# fails (EFBIG; SIGXFSZ ignored) rather than killing the writer unseen: it is
# `refused size` (round 4, H1). A writer that swallows its EFBIG (busybox
# awk) leaves its scratch without the scan's end line, which is `refused
# size` too (round 5, L1: _wt_scan_whole). The scratch is two such files at
# once, what the scan reads out of the commits and the gate's stderr (the
# upstream's fetch goes to the copy, through url.insteadOf, and no line is
# ever handed to grep through a temporary file): the floor holds two of them
# of the disk for every push (hostpush.PUSH_DISK).
mkdir "$WORK/gate.tmp" || refuse host "the host could not make its gate's scratch"
# The gate's own time (#1070 r3, C3): what is left of the run's deadline
# (CREW_PUSH_DEADLINE_S, the floor's; this script's clock started with it)
# less GATE_TAIL_S for the steps after it. Past it the gate is killed, its
# whole process group (timeout, without --foreground), and the push is
# `refused unscanned`, said as what it is: too large or slow to scan. The
# floor's deadline never fires on a scan.
# Under the reserve's cap, a gate out of time is the cap's (`time`, requeued).
out_of_time() {
  [ "$CAPPED" -eq 0 ] || refuse time "the reserved worker's time ran out before the secrets gate finished: the host queues this push again"
  refuse unscanned "$1"
}
gate_s=$((DEADLINE_S - SECONDS - GATE_TAIL_S))
[ "$gate_s" -ge 5 ] || out_of_time "no time was left to read this push for secrets (the host's ${DEADLINE_S} s): push again, with fewer or smaller changes"
gate_t0=$SECONDS
# shellcheck disable=SC2016 # the script expands in its own bash
hits="$(GATE_DISK="$GATE_DISK" MEM_MB="$MEM_MB" WORK="$WORK" LIB="$LIB" \
  timeout -k 5 "$gate_s" bash -c '
  set -uo pipefail
  ulimit -v $((MEM_MB * 1024)) 2>/dev/null || [ "$(ulimit -v)" != unlimited ] || exit 2
  ulimit -f $(( (GATE_DISK + 1023) / 1024 )) 2>/dev/null || [ "$(ulimit -f)" != unlimited ] || exit 2
  trap "" XFSZ
  exec 2>"$WORK/gate.err"
  export TMPDIR="$WORK/gate.tmp" DUTY_DIR="$WORK/duty"
  mkdir -p "$DUTY_DIR"
  source "$LIB/common.sh" >/dev/null 2>&1 || exit 2
  source "$LIB/duty-builder.sh" >/dev/null 2>&1 || exit 2
  declare -F _wt_push_gate_hits >/dev/null || exit 2
  if declare -F _wt_gate_allow_globs >/dev/null && ! _wt_gate_allow_globs >/dev/null; then PUSH_GATE_ALLOW_NAMES=""; fi
  printf "%s %s %s %s\n" "$1" "$2" "refs/heads/$3" "$4" | _wt_push_gate_hits "$5" "$6"
' _ "$Q" "$HEAD" "$BRANCH" "${old:-$ZERO}" "$R" "$V" </dev/null)"
gate_rc=$?
gate_took=$((SECONDS - gate_t0))
head -c 65536 "$WORK/gate.err" >&2 2>/dev/null
# Past its scratch's cap, whatever the gate said (a write that failed there
# fails the read it was part of, and then the push, closed: never clean).
if grep -qi 'file too large' "$WORK/gate.err" 2>/dev/null \
  || grep -q "^unscanned: the scan's scratch was cut short" <<<"$hits"; then
  if [ "$GATE_DISK" -ge 1048576 ]; then cap_said="$((GATE_DISK >> 20)) MiB"; else cap_said="$((GATE_DISK >> 10)) KiB"; fi
  refuse size "the secrets gate would write more than $cap_said a file on the host for this push: push fewer or smaller changes at once"
fi
# Its time ran out (timeout's TERM, or the KILL after it): never clean.
if { [ "$gate_rc" -eq 124 ] || [ "$gate_rc" -eq 137 ]; } && [ "$gate_took" -ge "$gate_s" ]; then
  out_of_time "the secrets gate could not read this push within the host's ${gate_s} s: it is too large or slow to scan. Split it: push fewer commits, or smaller files, at once"
fi
case $gate_rc in
  0) ;;
  1) hits="" ;;
  # The gate could not finish, and said so (an `unscanned: …` line).
  2) grep -q '^unscanned: ' <<<"$hits" || refuse host "the host's secrets gate could not run" ;;
  *) refuse host "the host's secrets gate could not run (rc $gate_rc)" ;;
esac
if [ -n "$hits" ]; then
  said="$(paste -sd';' - <<<"$hits" | sed 's/;/; /g')"
  secret="$(grep -vE '^(unknown|unscanned|lfs|blocked|encoding):' <<<"$hits")"
  [ -z "$secret" ] || refuse secrets "$said — take the secret out of every commit the push sends (rewrite the unpushed history), then push again"
  kind="$(head -1 <<<"$hits")"; kind="${kind%%:*}"
  case "$kind" in unknown|unscanned|lfs|blocked|encoding) ;; *) kind=gate ;; esac
  refuse "$kind" "$said"
fi

# 6. Never a push to a READY pull request (#981).
# shellcheck disable=SC2031 # the gate's subshell above sets nothing of ours
err="$(READY_PUSH_REPO="$UPSTREAM" bash "$BIN/ready-push-check.sh" fork "https://github.com/$FORK.git" \
  <<<"refs/heads/$BRANCH $HEAD refs/heads/$BRANCH ${old:-$ZERO}" 2>&1 >/dev/null)" \
  || refuse ready "$(sed -n 's/^ready-push-check: REFUSED: //p' <<<"$err" | head -1) Return it to draft first (gh pr ready <n> --undo), then push."

# 7. The push, leased on what step 2 read. From here on the fork may change.
: >"$WORK/pushing" || refuse host "the host could not mark its push"
# shellcheck disable=SC2031 # the gate's subshell above sets nothing of ours
out="$(step git -C "$R" push --porcelain --no-verify "--force-with-lease=refs/heads/$BRANCH:$old" \
  "$FORK_URL" "$Q:refs/heads/$BRANCH")"
push_rc=$?
if [ "$push_rc" -ne 0 ]; then
  # GitHub's own refusal of the branch (porcelain `!`): nothing landed.
  # Anything else (the step's deadline, a dropped connection, no status
  # line at all) may have landed: unknown, never "nothing was pushed".
  rejected="$(awk -F'\t' -v r="$Q:refs/heads/$BRANCH" '$1 == "!" && $2 == r { print; exit }' <<<"$out" | cut -c1-300)"
  [ -n "$rejected" ] || refuse unknown "the host's push to GitHub did not finish (rc $push_rc): whether it landed is unknown. Check the fork (git fetch fork; git log fork/$BRANCH) before pushing again"
  refuse push "GitHub refused the push to $FORK's $BRANCH: $rejected"
fi
printf 'pushed %s\n' "$HEAD"
