#!/usr/bin/env bash
# .github/ci/shellcheck.sh — ci-shell's lint: every shell file, shellcheck -x.
#
# Run from the repository root, exactly as the workflow does:
#   .github/ci/shellcheck.sh            every file, SHELLCHECK_JOBS (3) at a time
#   .github/ci/shellcheck.sh FILE...    just those
#
# Each file is named, timed and bounded (600 s): a file that stalls fails with
# its name in a log GitHub keeps, instead of the job hitting its limit and
# losing the log (the 46-minute stalls after #787).
#
# Every file gets ShellCheck's full analysis, data-flow included. It grows with
# what a file pulls in through -x: a suite that sources duty-builder.sh and the
# drill helpers peaks around 2.5 GiB. shared/test/common.sh, at 11,000 lines,
# passed 5 GiB and took the runner down from #918 on, so #925 linted the suites
# without data-flow until #922 split that file into suites of a few thousand
# lines at most.
#
# The files run in parallel, but by memory and not by CPU: SHELLCHECK_JOBS (3
# by default) at a time, which keeps the heaviest three under 8 GiB on a 16 GB
# runner, and fewer when there are fewer CPUs.
set -uo pipefail

files=("$@")
if [ "${#files[@]}" -eq 0 ]; then
  shopt -s nullglob
  files=(install.sh dist/*.sh shared/bin/*.sh shared/lib/*.sh shared/lib/common/*.sh
         shared/install.sh shared/test/*.sh shared/test/common/*.sh cli/crew cli/lib/*.sh drill/*.sh
         fleet-floor/server/probe.sh fleet-floor/test/*.sh fleet-floor/test/stub-box
         shared/conf/fleet.defaults.conf examples/fleet.conf shared/conf/agents/*.conf
         shared/conf/roles/*.conf .github/ci/*.sh)
fi

# shellcheck disable=SC2317  # called through xargs, by name
lint_one() { # FILE — one file's lint, its output printed in one piece
  local f="$1" start=$SECONDS out rc
  out="$(timeout 600 shellcheck -x "$f" 2>&1)"; rc=$?
  {
    echo "::group::shellcheck $f: $((SECONDS - start))s"
    [ -z "$out" ] || printf '%s\n' "$out"
    echo "::endgroup::"
    [ "$rc" -eq 0 ] || echo "::error file=$f::shellcheck rc=$rc after $((SECONDS - start))s (124 = timed out)"
  } | flock -x "${TMPDIR:-/tmp}/crew-shellcheck.lock" cat
  return "$rc"
}
export -f lint_one

jobs="${SHELLCHECK_JOBS:-3}"
[ "$(nproc)" -ge "$jobs" ] || jobs="$(nproc)"
shellcheck --version | head -2
start=$SECONDS
# shellcheck disable=SC2016  # $1 is the child shell's, not this one's
printf '%s\0' "${files[@]}" | xargs -0 -P "$jobs" -n 1 bash -c 'lint_one "$1"' _
rc=$?
echo "shellcheck: ${#files[@]} files in $((SECONDS - start))s, $jobs at a time"
exit "$rc"
