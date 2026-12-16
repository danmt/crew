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
#
# And each file's peak is measured (#1066): ShellCheck runs under a small
# python3 wrapper that reads the child's ru_maxrss (GNU time is not on every
# runner), the peak is in the file's group title, and a file whose peak
# passes its limit (peak_max below: 4 GiB by default) fails by name. Budgeting
# three at a time is only sound while no one file grows past its share; the
# floor's run.sh reached ~6 GiB before it was split into parts.
set -uo pipefail

# peak_max FILE — the peak, in KiB, past which FILE fails. SHELLCHECK_PEAK_MAX_KIB
# set by the caller applies to every file; otherwise 4 GiB, except the files
# below, which were past it when the guard landed (#1066). Each is allowed its
# measured peak plus a quarter (shellcheck 0.10.0, measured at 6fa79ac), not a
# budget to grow into: lowering a row, or deleting it after a split, is the
# way to move. A new file past 4 GiB fails by name.
# shellcheck disable=SC2317  # called through xargs, by name
peak_max() {
  [ -z "${SHELLCHECK_PEAK_MAX_KIB:-}" ] || { echo "$SHELLCHECK_PEAK_MAX_KIB"; return; }
  case "$1" in
    shared/test/builder.sh) echo 12875140 ;;  # measured 10300112 KiB (9.8 GiB)
    shared/test/drill.sh)   echo 5912020 ;;   # measured 4729616 KiB (4.5 GiB)
    *) echo 4194304 ;;
  esac
}
export -f peak_max

files=("$@")
if [ "${#files[@]}" -eq 0 ]; then
  shopt -s nullglob
  files=(install.sh dist/*.sh shared/bin/*.sh shared/lib/*.sh shared/lib/common/*.sh
         shared/install.sh shared/test/*.sh shared/test/common/*.sh cli/crew cli/lib/*.sh drill/*.sh
         fleet-floor/server/probe.sh fleet-floor/test/*.sh fleet-floor/test/parts/*.sh fleet-floor/test/stub-box
         shared/conf/fleet.defaults.conf examples/fleet.conf shared/conf/agents/*.conf
         shared/conf/roles/*.conf .github/ci/*.sh)
fi

# shellcheck disable=SC2317  # called through xargs, by name
lint_one() { # FILE — one file's lint, its output printed in one piece
  local f="$1" start=$SECONDS out rc peakf peak max
  max="$(peak_max "$f")"
  peakf="$(mktemp)"
  # The wrapper runs shellcheck as its one child and writes that child's peak
  # RSS (KiB, Linux ru_maxrss) to $peakf; a signal comes back as 128+N.
  out="$(timeout 600 python3 -c '
import resource, subprocess, sys
rc = subprocess.call(sys.argv[2:])
open(sys.argv[1], "w").write("%d\n" % resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
sys.exit(128 - rc if rc < 0 else rc)' "$peakf" shellcheck -x "$f" 2>&1)"; rc=$?
  peak="$(cat "$peakf" 2>/dev/null)"; rm -f "$peakf"
  case "$peak" in ''|*[!0-9]*) peak=0 ;; esac
  {
    echo "::group::shellcheck $f: $((SECONDS - start))s, peak $((peak / 1024)) MiB"
    [ -z "$out" ] || printf '%s\n' "$out"
    echo "::endgroup::"
    [ "$rc" -eq 0 ] || echo "::error file=$f::shellcheck rc=$rc after $((SECONDS - start))s (124 = timed out)"
    [ "$peak" -le "$max" ] || echo "::error file=$f::shellcheck peaked at $peak KiB, above its limit of $max KiB (peak_max): split what it sources (#1066)"
  } | flock -x "${TMPDIR:-/tmp}/crew-shellcheck.lock" cat
  [ "$peak" -le "$max" ] || [ "$rc" -ne 0 ] || rc=1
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
