#!/usr/bin/env bash
# crew-gh.sh — `gh`, for a member whose fleet reads through the host (#1024).
#
# With HOST_MIRROR=1 in the staged fleet.conf, load_conf puts this script
# first on PATH under the name `gh` ($DUTY_DIR/.gh-shim/gh), so the duty
# scripts and the agent keep typing `gh …`. Each call is sorted:
#
#   a READ on the allow-list (ghread_kind below; the host checks it again,
#   floor/ghread.py, and never trusts this sorting):
#       issue view|list   pr view|list|diff|checks   run view|list
#       repo view   release view|list   label list   workflow view|list
#       search issues|prs|commits (with --repo/-R)
#       api, reading only: no method but GET, and no field or input — except
#           `api graphql` with a query that is not a mutation
#     is posted on the bus as `gh-read` (crew-post.sh) and answered by the
#     ENGINE: it runs gh on the host with this member's own GitHub entry from
#     the host's credential pool, scoped to the member's repositories, and
#     writes the answer back into this box through the host's exec
#     (`crew-gh.sh --deliver`), into $DUTY_DIR/ghread/<id>/. This script
#     prints it and exits with gh's own status.
#   ANYTHING ELSE (writes, auth, a --web or --watch read) runs the box's own
#     gh, unchanged, until #1024's later PRs move writes to the host and take
#     the box's token away.
#
# What gh would have read from the working directory, the shim reads and
# sends: the repository of the checkout (`cwd_repo`) and, for `pr view|checks|
# diff` with no pull request named, the current branch as <fork-owner>:<branch>.
#
#   crew-gh.sh --kind ARGS…     prints `read` or `pass` (what the shim would do)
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

# ghread_kind ARGS… — `read` for an allow-listed read, else `pass`.
ghread_kind() {
  local cmd="${1:-}" sub="${2:-}" a method="" fields=0 query="" input=0 endpoint="" prev=""
  for a in "$@"; do
    case "$a" in --web|-w|--watch|--interactive|-i) [ "$cmd" = api ] || { echo pass; return; } ;; esac
  done
  case "$cmd $sub" in
    "issue view"|"issue list"|"pr view"|"pr list"|"pr diff"|"pr checks"|"run view"|"run list"| \
    "repo view"|"release view"|"release list"|"label list"|"workflow view"|"workflow list")
      echo read; return ;;
    "search issues"|"search prs"|"search commits")
      for a in "$@"; do case "$a" in --repo|--repo=*|-R) echo read; return ;; esac; done
      echo pass; return ;;
  esac
  [ "$cmd" = api ] || { echo pass; return; }
  shift
  for a in "$@"; do
    case "$prev" in
      -X|--method) method="${a^^}"; prev=""; continue ;;
      -f|-F|--field|--raw-field)
        fields=1
        case "$a" in query=*) query="${a#query=}" ;; esac
        prev=""; continue ;;
      --input) input=1; prev=""; continue ;;
      -H|--header|-q|--jq|-t|--template|--cache|-p|--preview|--hostname) prev=""; continue ;;
    esac
    case "$a" in
      -X|--method|-f|-F|--field|--raw-field|--input|-H|--header|-q|--jq|-t|--template|--cache|-p|--preview|--hostname) prev="$a" ;;
      --method=*) method="${a#--method=}"; method="${method^^}" ;;
      -X?*) method="${a#-X}"; method="${method^^}" ;;
      --field=*|--raw-field=*) fields=1; case "${a#*=}" in query=*) query="${a#*=query=}" ;; esac ;;
      --input=*) input=1 ;;
      -*) ;;
      *) [ -n "$endpoint" ] || endpoint="$a" ;;
    esac
  done
  [ "$input" -eq 0 ] || { echo pass; return; }
  if [ -n "$method" ]; then
    [ "$method" = GET ] && echo read || echo pass
    return
  fi
  [ "$fields" -eq 1 ] || { echo read; return; }
  # Fields and no method is a POST: only a graphql query reads.
  if [ "${endpoint#/}" = graphql ] && [ -n "$query" ] && [[ "${query#@}" = "$query" ]] \
     && ! [[ "$query" =~ ^[[:space:]]*mutation([^A-Za-z0-9_]|$) ]]; then
    echo read
  else
    echo pass
  fi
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
  --kind) shift; ghread_kind "$@"; exit 0 ;;
  --deliver) deliver "${2:-}" ;;
esac

if [ "$(ghread_kind "$@")" != read ]; then
  g="$(real_gh)" || { echo "crew-gh: no gh on PATH for '$*'" >&2; exit 127; }
  exec "$g" "$@"
fi

command -v jq >/dev/null || { echo "crew-gh: jq is required" >&2; exit 1; }
# What gh would have read from the working directory.
cwd_repo="$(git config --get crew.fork-upstream 2>/dev/null || git config --get crew.mirror-repo 2>/dev/null || true)"
if [ -z "$cwd_repo" ]; then
  u="$(git config --get remote.origin.url 2>/dev/null || true)"; u="${u%.git}"
  case "$u" in https://github.com/*/*) cwd_repo="${u#https://github.com/}" ;; git@github.com:*/*) cwd_repo="${u#git@github.com:}" ;; esac
fi
branch="$(git symbolic-ref --short -q HEAD 2>/dev/null || true)"
fork="$(git config --get crew.fork-repository 2>/dev/null || true)"
[ -z "$branch" ] || [ -z "$fork" ] || branch="${fork%%/*}:$branch"

# Answers nobody read (a shim that gave up) go after an hour.
find "$ANSWERS" -mindepth 1 -maxdepth 1 -mmin +60 -exec rm -rf {} + 2>/dev/null || true
argv="$(jq -cn '$ARGS.positional' --args -- "$@")"
id="$("$BIN/crew-post.sh" gh-read --body "$argv" --set "cwd_repo=$cwd_repo" --set "branch=$branch")" \
  || { echo "crew-gh: the read could not be posted to the host" >&2; exit 1; }
deadline=$(( $(date +%s) + WAIT_S ))
reply="$DUTY_DIR/inbox/new/$id.reply"
while :; do
  if [ -f "$ANSWERS/$id/rc" ]; then
    cat -- "$ANSWERS/$id/out"
    cat -- "$ANSWERS/$id/err" >&2
    rc="$(cat -- "$ANSWERS/$id/rc")"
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
