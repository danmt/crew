#!/usr/bin/env bash
# fleet-floor/test/parts/cli.sh — run.sh's cli part (#1066): cli.sh, `crew floor` itself.
# Its own entry, so `shellcheck -x` on it follows only this part's files.
# Run it as `run.sh --part cli`; run directly, it supervises its own reaping.
# Its body moved from run.sh verbatim, the `if [ "$PART" = ... ]` blocks too.
# shellcheck source-path=SCRIPTDIR/..
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FLOOR="$(dirname "$HERE")"
# Whatever this part starts dies with it (shared/test/reap.sh): run.sh
# --part already supervises the process this script runs in; run on its own,
# the part supervises itself.
if [ -z "${CREW_TEST_REAP_TOKEN:-}" ]; then
  # shellcheck source=shared/test/reap.sh
  source "$(dirname "$FLOOR")/shared/test/reap.sh"
  test_reap_supervise "$@"
fi

BROWSER=1
while [ $# -gt 0 ]; do
  case "$1" in
    --no-browser) BROWSER=0 ;;
    *) echo "parts/cli.sh: unknown argument: $1 (see run.sh --help)" >&2; exit 2 ;;
  esac
  shift
done
PART=cli
# shellcheck source=lib.sh
source "$HERE/lib.sh"

export PORT USER PASSWD TMP
# ---- part: cli -------------------------------------------------------------
# `crew floor` itself: the only part an operator types, and where the auth
# decision is made. Its own part, because cli.sh re-exports FLOOR_STATE,
# FLOOR_FIXTURE and CREW_FLOOR_ROSTER to a scratch dir it removes at its end:
# a reader after it in the same shell named a directory that was gone.
if [ "$PART" = cli ]; then
  # shellcheck source=cli.sh
  source "$HERE/cli.sh"
fi

finish
