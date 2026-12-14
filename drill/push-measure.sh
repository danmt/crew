#!/usr/bin/env bash
# drill/push-measure.sh — what a push through the host costs against a direct
# push (#1024 PR 2), measured on a large repository on this machine's disk.
#
# Builds (or takes, --repo) an upstream repository, the host's copy of it (a
# mirror clone), a member's fork and a member's checkout, all local, then for
# each scenario pushes the same commits two ways from fresh copies:
#
#   direct   `git push` from the checkout to the fork, as a box does today;
#            the bytes are the thin pack git sends (pack-objects --thin over
#            what the fork lacks, as send-pack builds it).
#   host     what crew-push.sh does in the box (the bundle against the
#            checkout's origin and fork tracking refs) and then what
#            shared/lib/host/push-recv.sh does on the host (scratch clone of
#            the copy, the fork's refs, the bundle verified and fetched, the
#            secrets gate, the ready rule against a stub gh that answers
#            "no PR", the leased push). The bus's own round trip — the outbox
#            watcher's rescan, at most CREW_BUS_RESCAN_S (5 s) — is not in it.
#
# No network: "GitHub" is a directory. Every number is the median of --runs.
#
#   push-measure.sh [--mb N] [--commits N] [--runs N] [--repo DIR] [--keep] [--out FILE]
#
#   --mb N       the synthetic upstream's size in MiB of incompressible blobs (200)
#   --commits N  its history's length (2000)
#   --repo DIR   measure on DIR's history instead (a clone of it is made)
#   --out FILE   also write the table there (markdown)
#   --keep       leave the scratch directory (its path is printed)
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"
RECV="$ROOT/shared/lib/host/push-recv.sh"
MB=200 COMMITS=2000 RUNS=3 REPO="" KEEP=0 OUT=""
while [ $# -gt 0 ]; do
  case "$1" in
    --mb) MB="$2"; shift 2 ;;
    --commits) COMMITS="$2"; shift 2 ;;
    --runs) RUNS="$2"; shift 2 ;;
    --repo) REPO="$(cd "$2" && pwd)" || exit 2; shift 2 ;;
    --keep) KEEP=1; shift ;;
    --out) OUT="$2"; shift 2 ;;
    *) echo "usage: push-measure.sh [--mb N] [--commits N] [--runs N] [--repo DIR] [--keep] [--out FILE]" >&2; exit 2 ;;
  esac
done
[[ "$MB" =~ ^[1-9][0-9]*$ && "$COMMITS" =~ ^[1-9][0-9]*$ && "$RUNS" =~ ^[1-9][0-9]*$ ]] || { echo "push-measure: numbers only" >&2; exit 2; }
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0 LC_ALL=C
export GIT_AUTHOR_NAME=bot GIT_AUTHOR_EMAIL=bot@example.com GIT_COMMITTER_NAME=bot GIT_COMMITTER_EMAIL=bot@example.com
S="$(mktemp -d "${TMPDIR:-/tmp}/push-measure.XXXXXX")"
if [ "$KEEP" = 1 ]; then echo "push-measure: scratch at $S" >&2; else trap 'rm -rf "$S"' EXIT; fi
GH="$S/github" UP="$S/github/acme/app.git" M="$S/state/mirrors/f1/acme/app.git"
ms() { echo $(( ${EPOCHREALTIME/./} / 1000 )); }
say() { printf 'push-measure: %s\n' "$*" >&2; }

# --- the upstream ---------------------------------------------------------------
t0="$(ms)"
if [ -n "$REPO" ]; then
  git clone -q --bare --no-local "$REPO" "$UP" || exit 1
  git -C "$UP" symbolic-ref HEAD "refs/heads/$(git -C "$UP" for-each-ref --count=1 --format='%(refname:lstrip=2)' refs/heads/)"
else
  # COMMITS commits, each adding or rewriting a few files of random bytes:
  # MB MiB of blobs no delta or zlib makes smaller, like a repository's
  # binary history, through git fast-import.
  git init -q --bare -b main "$UP"
  per=$(( MB * 1048576 / COMMITS )); [ "$per" -ge 1 ] || per=1
  python3 - "$COMMITS" "$per" <<'PY' | git -C "$UP" fast-import --quiet || exit 1
import os, sys
n, per = int(sys.argv[1]), int(sys.argv[2])
w = sys.stdout.buffer.write
for i in range(n):
    files = []
    left, k = per, 0
    while left > 0:
        size = min(left, 64 * 1024)
        data = os.urandom(size)
        w(b"blob\nmark :%d\ndata %d\n" % (i * 1000 + k + 1, size) + data + b"\n")
        files.append((i * 1000 + k + 1, "d%03d/f%05d.bin" % ((i + k) % 200, (i * 7 + k) % 20000)))
        left -= size
        k += 1
    msg = b"commit %d" % i
    w(b"commit refs/heads/main\nmark :%d\ncommitter bot <bot@example.com> %d +0000\ndata %d\n%s\n"
      % (10 ** 8 + i, 1700000000 + i, len(msg), msg))
    if i:
        w(b"from :%d\n" % (10 ** 8 + i - 1))
    for mark, path in files:
        w(b"M 100644 :%d %s\n" % (mark, path.encode()))
    w(b"\n")
PY
  git -C "$UP" repack -adq
fi
say "upstream: $(du -sm "$UP" | cut -f1) MiB, $(git -C "$UP" rev-list --count HEAD) commits ($(( $(ms) - t0 )) ms to build)"
git clone -q --mirror "$UP" "$M"
git clone -q --bare "$UP" "$GH/bot-one/app.git"
DEFAULT="$(git -C "$UP" symbolic-ref --short HEAD)"
mkdir -p "$S/ghbin"
printf '#!/bin/sh\necho "[]"\n' >"$S/ghbin/gh"; chmod +x "$S/ghbin/gh"

# scenario NAME FILES KIB COMMITS — a branch of COMMITS commits off the default
# branch, each rewriting FILES files with KIB KiB of new random bytes.
declare -a ROWS=()
scenario() {
  local name="$1" files="$2" kib="$3" ncommits="$4" run sha d_ms d_bytes h_ms h_bytes b_ms w box i f
  local -a dms=() dby=() hms=() hby=() bms=()
  for ((run = 1; run <= RUNS; run++)); do
    rm -rf "$S/fork.git" "$S/box"
    git clone -q --bare "$GH/bot-one/app.git" "$S/fork.git"
    git clone -q "$UP" "$S/box"
    box="$S/box"
    git -C "$box" remote add fork "$S/fork.git" && git -C "$box" fetch -q fork
    git -C "$box" checkout -qb "m-$name"
    for ((i = 1; i <= ncommits; i++)); do
      for ((f = 1; f <= files; f++)); do head -c $((kib * 1024)) /dev/urandom >"$box/new-$f.bin"; done
      git -C "$box" add -A && git -C "$box" commit -qm "$name $i"
    done
    sha="$(git -C "$box" rev-parse HEAD)"
    # direct: the thin pack send-pack builds, then the push itself, timed.
    d_bytes="$({ echo "$sha"; git -C "$box" for-each-ref --format='^%(objectname)' refs/remotes/fork/; } \
      | git -C "$box" pack-objects --revs --thin --stdout --delta-base-offset -q 2>/dev/null | wc -c)"
    t0="$(ms)"; git -C "$box" push -q fork "m-$name" || exit 1; d_ms=$(( $(ms) - t0 ))
    # The direct push moved the box's tracking ref; the host's run starts as the direct one did.
    git -C "$box" update-ref -d "refs/remotes/fork/m-$name"
    # host: the fork as it was, then the bundle and push-recv.sh.
    rm -rf "$S/fork.git"; git clone -q --bare "$GH/bot-one/app.git" "$S/fork.git"
    rm -rf "$GH/bot-one/app.git.real"; mv "$GH/bot-one/app.git" "$GH/bot-one/app.git.real"; mv "$S/fork.git" "$GH/bot-one/app.git"
    t0="$(ms)"
    git -C "$box" update-ref refs/crew-push/0123456789abcdef0123456789abcdef "$sha"
    { echo refs/crew-push/0123456789abcdef0123456789abcdef; git -C "$box" for-each-ref --format='^%(objectname)' refs/remotes/origin/ refs/remotes/fork/; } \
      | git -C "$box" bundle create -q "$S/in.bundle" --stdin 2>/dev/null || exit 1
    b_ms=$(( $(ms) - t0 )); h_bytes="$(stat -c %s "$S/in.bundle")"
    w="$(mktemp -d "$S/work.XXXXXX")"; mv "$S/in.bundle" "$w/in.bundle"
    t0="$(ms)"
    v="$(PATH="$S/ghbin:$PATH" CREW_PUSH_GITHUB="$GH" CREW_PUSH_TOKEN=x GH_TOKEN=x READY_PUSH_RECHECK_SECONDS=0 \
      bash "$RECV" "$M" "$w" "$w/in.bundle" b1 "m$run" acme/app bot-one/app "$DEFAULT" "m-$name" "$sha" - 0 "$h_bytes" 2>/dev/null | tail -1)"
    h_ms=$(( $(ms) - t0 ))
    rm -rf "$w"; rm -rf "$GH/bot-one/app.git"; mv "$GH/bot-one/app.git.real" "$GH/bot-one/app.git"
    [ "$v" = "pushed $sha" ] || { say "$name: the host's push said: $v"; exit 1; }
    dms+=("$d_ms") dby+=("$d_bytes") hms+=("$h_ms") hby+=("$h_bytes") bms+=("$b_ms")
  done
  med() { printf '%s\n' "$@" | sort -n | awk '{ a[NR] = $1 } END { print a[int((NR + 1) / 2)] }'; }
  ROWS+=("$(printf '| %s | %d×%d×%d KiB | %s | %s | %s | %s | %s |' "$name" "$ncommits" "$files" "$kib" \
    "$(med "${dby[@]}")" "$(med "${hby[@]}")" "$(med "${dms[@]}")" "$(med "${bms[@]}")" "$(med "${hms[@]}")")")
  say "${ROWS[-1]}"
}

scenario one-small-commit 1 4 1
scenario a-day-of-work 20 16 10
scenario large-change 50 512 4

{
  echo "Upstream: $(du -sm "$UP" | cut -f1) MiB packed, $(git -C "$UP" rev-list --count HEAD) commits; median of $RUNS runs; local disk, no network."
  echo
  echo "| scenario | commits×files×size | direct pack (bytes) | host bundle (bytes) | direct push (ms) | box bundle (ms) | host push-recv (ms) |"
  echo "|---|---|---|---|---|---|---|"
  printf '%s\n' "${ROWS[@]}"
} | tee ${OUT:+"$OUT"}
