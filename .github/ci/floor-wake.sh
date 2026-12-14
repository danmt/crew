#!/usr/bin/env bash
# .github/ci/floor-wake.sh — does a change wake the floor's browser walk (#979)?
#
#   floor-wake.sh --pr <owner/repo> <number>          the PR's files, through `gh`
#   floor-wake.sh --push <owner/repo> <before> <after> [forced]
#                                                     the pushed range, through `gh`
#   floor-wake.sh --all                                yes (schedule, dispatch)
#   floor-wake.sh --classify <pr|push>                 paths on stdin, one per line
#
# Prints `floor=<true|false>`, and writes the same to $GITHUB_OUTPUT when set.
#
# The walk was its own workflow, ci-floor.yml, with native `paths:` filters.
# In ci.yml it shares ci-shell's native filter, which already names every
# floor path, so a change that reaches ci.yml at all may still be one the walk
# never ran for: these are ci-floor.yml's filters, path for path, read by the
# shell loop's `plan` job — no job of its own (#138). Any doubt — the API
# failing, more files than one page lists, a push with no base, a force push
# (the compare from the old head no longer lists what the range dropped) — wakes the
# walk, as a native filter that cannot see runs the workflow: a skipped walk
# must never stand in for one nobody evaluated.
set -uo pipefail
API_FILE_LIMIT=300

# A pull request wakes the walk for cli/crew, cli/lib/ and shared/lib/host/ as well
# (#902: a member's actions on the floor run the CLI's own verbs over the host
# library); a push to main only for the floor's own paths.
floor_path() { # <pr|push> <path>
  case "$2" in
    fleet-floor/* | .github/workflows/ci.yml) return 0 ;;
  esac
  if [ "$1" = pr ]; then
    case "$2" in cli/crew | cli/lib/* | shared/lib/host/*) return 0 ;; esac
  fi
  return 1
}

emit() { # <true|false>
  printf 'floor=%s\n' "$1"
  if [ -n "${GITHUB_OUTPUT:-}" ]; then printf 'floor=%s\n' "$1" >>"$GITHUB_OUTPUT"; fi
}

classify() { # <pr|push> — paths on stdin
  local kind="$1" floor=false p
  while IFS= read -r p; do
    [ -n "$p" ] || continue
    floor_path "$kind" "$p" && floor=true
  done
  emit "$floor"
}

# from_api <pr|push> <files> — classify a listing, or wake when it is as long
# as one page: then we do not know what we did not see.
from_api() {
  if [ "$(printf '%s\n' "$2" | sed '/^$/d' | wc -l)" -ge "$API_FILE_LIMIT" ]; then
    emit true
  else
    printf '%s\n' "$2" | classify "$1"
  fi
}

case "${1:-}" in
  --all) emit true ;;
  --classify)
    case "${2:-}" in
      pr | push) classify "$2" ;;
      *) echo "floor-wake.sh: --classify takes pr or push" >&2; exit 2 ;;
    esac ;;
  --pr)
    [ $# -eq 3 ] || { echo "floor-wake.sh: --pr <owner/repo> <number>" >&2; exit 2; }
    # A renamed file counts by both its names, as a native filter does.
    if files="$(gh api --paginate "repos/$2/pulls/$3/files?per_page=100" \
      --jq '.[] | .filename, (.previous_filename // empty)')"; then
      from_api pr "$files"
    else
      echo "floor-wake.sh: the PR's files could not be read; waking the walk" >&2
      emit true
    fi ;;
  --push)
    [ $# -eq 4 ] || [ $# -eq 5 ] || { echo "floor-wake.sh: --push <owner/repo> <before> <after> [forced]" >&2; exit 2; }
    if [ "${5:-}" = true ]; then
      echo "floor-wake.sh: a force push; waking the walk" >&2; emit true; exit 0
    fi
    case "$3" in
      "" | *[!0]*) ;;
      *) echo "floor-wake.sh: a push with no base; waking the walk" >&2; emit true; exit 0 ;;
    esac
    if files="$(gh api "repos/$2/compare/$3...$4" \
      --jq '.files[]? | .filename, (.previous_filename // empty)')"; then
      from_api push "$files"
    else
      echo "floor-wake.sh: the pushed range could not be read; waking the walk" >&2
      emit true
    fi ;;
  *)
    echo "usage: floor-wake.sh --all | --classify <pr|push> | --pr <repo> <n> | --push <repo> <before> <after> [forced]" >&2
    exit 2 ;;
esac
