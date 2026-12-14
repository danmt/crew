#!/usr/bin/env bash
# Contract tests for .github/ci/floor-wake.sh — offline, `gh` stubbed (#979).
# The properties under test: the walk wakes on exactly the paths ci-floor.yml's
# `paths:` filters named, and every doubt wakes it.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
WAKE="$HERE/floor-wake.sh"
PASS=0; FAIL=0
t() {  # t <name> <expected> <actual>
  if [ "$2" = "$3" ]; then PASS=$((PASS+1)); else FAIL=$((FAIL+1)); printf 'FAIL %s\n  expected: %s\n  actual:   %s\n' "$1" "$2" "$3"; fi
}
of() { printf '%s\n' "${@:2}" | "$WAKE" --classify "$1" 2>/dev/null; }

# ci-floor.yml's pull_request filter, path for path.
for p in fleet-floor/server/floor.py fleet-floor/README.md .github/workflows/ci.yml cli/crew cli/lib/core.sh shared/lib/host/run.sh; do
  t "pr-wakes-for-$p" floor=true "$(of pr "$p")"
done
# ...and its narrower push filter.
for p in fleet-floor/build.sh .github/workflows/ci.yml; do
  t "push-wakes-for-$p" floor=true "$(of push "$p")"
done
for p in cli/crew cli/lib/core.sh shared/lib/host/run.sh; do
  t "push-sleeps-for-$p" floor=false "$(of push "$p")"
done
t engine-paths-sleep floor=false "$(of pr shared/lib/common/ledger.sh cli/README.md drill/rehearsal.sh .github/ci/plan.sh)"
t a-prefix-is-not-the-path floor=false "$(of pr cli/crew.bak cli/library.sh shared/lib/hostname.sh fleet-floorplan.md)"
t docs-sleep floor=false "$(of pr README.md changelog.d/979.md)"
t one-floor-path-among-many-wakes floor=true "$(of pr README.md shared/lib/x.sh fleet-floor/src/app.js)"
t nothing-sleeps floor=false "$(printf '' | "$WAKE" --classify pr)"
t all-wakes floor=true "$("$WAKE" --all)"

# The API paths, through a stub `gh` on PATH.
STUB="$(mktemp -d)"; trap 'rm -rf "$STUB"' EXIT
cat >"$STUB/gh" <<'EOF'
#!/usr/bin/env bash
# Answer only the calls floor-wake.sh must make: the PR's files paginated,
# the push's before...after range, each through a jq that keeps a rename's
# old name. Anything else is an empty listing, which sleeps.
# Serve canned API JSON through the caller's own --jq, so the filter is
# under test too. Anything but the two calls floor-wake.sh must make is an
# empty listing, which sleeps.
if [ $# -eq 5 ] && [ "$1 $2 $3 $4" = "api --paginate repos/o/r/pulls/1/files?per_page=100 --jq" ]; then jqx="$5"; shape=pr
elif [ $# -eq 4 ] && [ "$1 $2 $3" = "api repos/o/r/compare/abc...def --jq" ]; then jqx="$4"; shape=push
else exit 0; fi
[ "${GH_STUB:-}" = fail ] && exit 1
case "${GH_STUB:-}" in
  engine) list='[{"filename":"shared/lib/x.sh"}]' ;;
  rename) list='[{"filename":"fleet-floor/floor.md","previous_filename":"docs/floor.md"},{"filename":"README.md"}]' ;;
  rename-out) list='[{"filename":"docs/floor.md","previous_filename":"fleet-floor/floor.md"}]' ;;
  page) list="$(seq 1 300 | jq -R '{filename:("shared/"+.+".sh")}' | jq -cs .)" ;;
  *) list='[]' ;;
esac
if [ "$shape" = push ]; then jq -r "$jqx" <<<"{\"files\":$list}"; else jq -r "$jqx" <<<"$list"; fi
EOF
chmod +x "$STUB/gh"
api() { PATH="$STUB:$PATH" GH_STUB="$1" "$WAKE" "${@:2}" 2>/dev/null; }
t pr-engine-sleeps floor=false "$(api engine --pr o/r 1)"
t pr-a-rename-counts-by-both-names floor=true "$(api rename --pr o/r 1)"
t pr-an-unreadable-listing-wakes floor=true "$(api fail --pr o/r 1)"
t pr-a-rename-out-counts-by-old-name floor=true "$(api rename-out --pr o/r 1)"
t push-a-rename-counts-by-both-names floor=true "$(api rename --push o/r abc def)"
t push-a-rename-out-counts floor=true "$(api rename-out --push o/r abc def)"
t pr-a-full-page-wakes floor=true "$(api page --pr o/r 1)"
t push-engine-sleeps floor=false "$(api engine --push o/r abc def)"
t push-an-unreadable-range-wakes floor=true "$(api fail --push o/r abc def)"
t push-with-no-base-wakes floor=true "$(api engine --push o/r 0000000000000000000000000000000000000000 def)"
t push-a-full-page-wakes floor=true "$(api page --push o/r abc def)"
t push-forced-wakes floor=true "$(api engine --push o/r abc def true)"
t push-not-forced-reads-the-range floor=false "$(api engine --push o/r abc def false)"
t push-empty-forced-reads-the-range floor=false "$(api engine --push o/r abc def '')"
OUT="$STUB/out"; : >"$OUT"
GITHUB_OUTPUT="$OUT" "$WAKE" --classify pr <<<"fleet-floor/x" >/dev/null
t writes-github-output floor=true "$(cat "$OUT")"
"$WAKE" --classify nope </dev/null >/dev/null 2>&1
t a-bad-kind-is-a-usage-error 2 "$?"

echo "floor-wake: $PASS ok, $FAIL failed"
[ "$FAIL" -eq 0 ]
