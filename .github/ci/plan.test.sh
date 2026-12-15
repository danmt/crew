#!/usr/bin/env bash
# Contract tests for .github/ci/plan.sh — offline, no network (#756). The
# property under test is the one the map's comment states: it can narrow only
# by naming a path, so every unknown shape runs everything.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PLAN="$HERE/plan.sh"
PASS=0; FAIL=0
t() {  # t <name> <expected> <actual>
  if [ "$2" = "$3" ]; then PASS=$((PASS+1)); else FAIL=$((FAIL+1)); printf 'FAIL %s\n  expected: %s\n  actual:   %s\n' "$1" "$2" "$3"; fi
}
plan() { printf '%s\n' "$@" | "$PLAN" --paths-from - 2>/dev/null; }
full_of() { grep '^full=' <<<"$1" | cut -d= -f2; }
suites_of() { grep '^suites=' <<<"$1" | cut -d= -f2- | jq -r '.[]' | paste -sd, -; }
ALL_N="$("$PLAN" --all | grep '^suites=' | cut -d= -f2- | jq length)"

out="$(plan shared/lib/common/ledger.sh)"
t plan-one-module-names-its-suites "builder,builder-flow,cli-host,common,common/ledger,drill-install,host-engine,install-manifest,rehearsal-legs,rehearsal-notify,review,triage" "$(suites_of "$out")"
t plan-one-module-is-not-full 0 "$(full_of "$out")"
out="$(plan shared/test/common/breaker.sh)"
t plan-a-test-file-maps-by-name "common/breaker" "$(suites_of "$out")"
out="$(plan shared/test/drill.sh)"
t plan-a-standalone-test-file-maps-by-name "drill" "$(suites_of "$out")"
out="$(plan shared/test/claim.test.sh)"
t plan-a-test-file-with-no-suite-id-runs-everything 1 "$(full_of "$out")"
out="$(plan shared/docs/host-maintenance.md)"
t plan-docs-need-no-suite "" "$(suites_of "$out")"
t plan-docs-are-not-full 0 "$(full_of "$out")"
# A cut (#926): the version bump runs the suites that read VERSION, and the
# drill record runs nothing.
out="$(plan VERSION drills/0.1.4-rc29.md)"
t plan-a-cut-runs-the-suites-that-read-version \
  "artifact,boot-gate,cli-host,cli-lifecycle,cli-reset,common/identity,drill,drill-install,host-engine,install-lifecycle,install-manifest,release" "$(suites_of "$out")"
t plan-a-cut-is-not-full 0 "$(full_of "$out")"
out="$(plan drills/0.1.4-rc28.md)"
t plan-a-round-record-needs-no-suite "" "$(suites_of "$out")"
out="$(plan README.md)"
t plan-an-unmapped-path-runs-everything 1 "$(full_of "$out")"
t plan-everything-is-every-suite "$ALL_N" "$(grep '^suites=' <<<"$out" | cut -d= -f2- | jq length)"
out="$(plan shared/lib/common/ledger.sh shared/test/lib.sh)"
t plan-full-wins-the-union 1 "$(full_of "$out")"
out="$(plan shared/lib/duty-review.sh shared/lib/duty-reaper.sh)"
t plan-two-paths-union-their-suites "mirror,reaper,review" "$(suites_of "$out")"
out="$(plan .github/ci/suites.map)"
t plan-the-map-itself-runs-everything 1 "$(full_of "$out")"
# The CLI's modules (#1058) run exactly the suites its entry point runs.
cli_entry="$(suites_of "$(plan cli/crew)")"
t plan-the-cli-is-not-full 0 "$(full_of "$(plan cli/crew)")"
# Every suite with a guard that reads the CLI's text (CREW_CLI_SOURCES) runs
# on a change to it: drill, release and vitals were missing until #1058
# (fl1013-the-verbs-words-are-the-clis, the-host-tick-joins-the-release-reasons,
# headroom-policy-stays-box-side). A new such guard in a new suite reds here.
cli_readers=0
for f in "$HERE"/../../shared/test/*.sh; do
  s="$(basename "$f" .sh)"
  if [ "$s" = lib ] || ! grep -q 'CREW_CLI_SOURCES' "$f"; then continue; fi
  cli_readers=$((cli_readers + 1))
  case ",$cli_entry," in *",$s,"*) r=routed ;; *) r=missing ;; esac
  t "plan-the-cli-runs-the-suites-that-read-its-text[$s]" routed "$r"
done
t plan-the-cli-text-readers-are-found "$([ "$cli_readers" -ge 3 ] && echo yes)" yes
# Every suite that names a module's path runs on a change to the CLI: artifact
# and install-lifecycle pin cli/lib/core.sh in the shipped tree, and were
# missing until #1058's review.
cli_namers=0
for f in "$HERE"/../../shared/test/*.sh; do
  s="$(basename "$f" .sh)"
  if [ "$s" = lib ] || ! grep -q 'cli/lib/' "$f"; then continue; fi
  cli_namers=$((cli_namers + 1))
  case ",$cli_entry," in *",$s,"*) r=routed ;; *) r=missing ;; esac
  t "plan-the-cli-runs-the-suites-that-name-a-module[$s]" routed "$r"
done
t plan-the-cli-module-namers-are-found "$([ "$cli_namers" -ge 2 ] && echo yes)" yes
for p in cli/lib/core.sh cli/lib/tick-run.sh cli/lib/help.sh; do
  t "plan-a-cli-module-runs-the-entry-points-suites[$p]" "$cli_entry" "$(suites_of "$(plan "$p")")"
  t "plan-a-cli-module-is-not-full[$p]" 0 "$(full_of "$(plan "$p")")"
done
out="$(plan fleet-floor/src/app.js)"
t plan-the-floor-runs-its-no-browser-suite "floor-no-browser" "$(suites_of "$out")"
out="$(plan)"
t plan-no-paths-runs-everything 1 "$(full_of "$out")"
# A specific rule sits above its catch-all and decides.
out="$(plan shared/lib/common/session.sh)"
t plan-first-match-decides-not-the-catch-all 0 "$(full_of "$out")"
out="$(plan shared/lib/common/something-new.sh)"
t plan-the-catch-all-runs-everything 1 "$(full_of "$out")"
# Every id the map names is a suite run-suite.sh can run.
bad=""
while IFS= read -r id; do
  [ "$id" = floor-no-browser ] && continue
  [ -f "$HERE/../../shared/test/$id.sh" ] || bad="$bad $id"
done < <(grep -v '^#' "$HERE/suites.map" | cut -f2 | tr ',' '\n' | grep -v -E '^(full|none)$' | sort -u)
t plan-every-mapped-id-is-a-suite "" "$bad"
# The aggregate entrypoint, shared/test/run.sh, EXECUTES each of lib.sh's
# SUITES rather than handing it to bash, so a suite committed without its
# mode bit is a `rc=126` there and nowhere in CI, whose run-suite.sh calls
# bash (#767 review: release, cli-store and credentials were 100644).
noexec=""
# shellcheck disable=SC1091  # the suite list, read for its SUITES array only
SUITES_LIST="$(bash -c '. "$1" >/dev/null 2>&1; printf "%s\n" "${SUITES[@]}"' _ "$HERE/../../shared/test/lib.sh")"
while IFS= read -r id; do
  [ -n "$id" ] || continue
  [ -x "$HERE/../../shared/test/$id.sh" ] || noexec="$noexec $id"
done <<<"$SUITES_LIST"
t plan-every-aggregate-suite-is-executable "" "$noexec"
# --all and a PR read that fails both run everything.
t plan-all-is-full 1 "$("$PLAN" --all | grep '^full=' | cut -d= -f2)"
stub="$(mktemp -d)"; printf '#!/usr/bin/env bash\nexit 1\n' >"$stub/gh"; chmod +x "$stub/gh"
out="$(PATH="$stub:$PATH" "$PLAN" --pr owner/repo 1 2>/dev/null)"; rm -rf "$stub"
t plan-unreadable-pr-runs-everything 1 "$(full_of "$out")"
# The files are read EVERY PAGE (the API caps one at 100): a PR of 300+ files
# runs everything, and a renamed file is planned by its old name too.
stub="$(mktemp -d)"
cat >"$stub/gh" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *--paginate*files*) i=0; while [ "$i" -lt "${STUB_FILES:-1}" ]; do echo "shared/docs/f$i.md"; i=$((i+1)); done; [ -z "${STUB_RENAMED_FROM:-}" ] || { echo "docs/moved.md"; echo "$STUB_RENAMED_FROM"; } ;;
  *) exit 1 ;;
esac
EOF
chmod +x "$stub/gh"
out="$(STUB_FILES=300 PATH="$stub:$PATH" "$PLAN" --pr owner/repo 1 2>/dev/null)"
t plan-a-pr-of-300-files-runs-everything 1 "$(full_of "$out")"
out="$(STUB_FILES=150 PATH="$stub:$PATH" "$PLAN" --pr owner/repo 1 2>/dev/null)"
t plan-a-pr-past-one-page-is-still-planned-by-path 0 "$(full_of "$out")"
t plan-reads-the-files-paginated 1 "$(STUB_FILES=1 PATH="$stub:$PATH" bash -c '"$0" --pr owner/repo 1 >/dev/null 2>&1; gh api --paginate x/files 2>/dev/null | wc -l' "$PLAN")"
out="$(STUB_FILES=1 STUB_RENAMED_FROM=shared/lib/common/ledger.sh PATH="$stub:$PATH" "$PLAN" --pr owner/repo 1 2>/dev/null)"
t plan-a-rename-is-planned-by-its-old-name-too 1 "$(suites_of "$out" | tr ',' '\n' | grep -cx 'common/ledger')"
rm -rf "$stub"
# $GITHUB_OUTPUT receives the same two lines.
tmp="$(mktemp)"; GITHUB_OUTPUT="$tmp" "$PLAN" --all >/dev/null; t plan-writes-github-output 2 "$(grep -c -E '^(full|suites)=' "$tmp")"; rm -f "$tmp"
# The store's module and the pause shell plan the suites that drive them
# through the CLI, not the floor's alone (#763 round 5).
out="$(plan fleet-floor/server/floor/store.py)"
t plan-the-store-plans-its-cli-suites "bus,cli-disk,cli-lifecycle,cli-reset,cli-store,floor-no-browser,host-sched,host-tick" "$(suites_of "$out")"
# The secrets gate moved out of duty-builder.sh (#1085) and plans exactly the
# suites duty-builder.sh plans: the file that sources it, and their readers.
t plan-the-secrets-gate-plans-as-duty-builder "$(suites_of "$(plan shared/lib/duty-builder.sh)")" "$(suites_of "$(plan shared/lib/secrets-gate.sh)")"
t plan-the-secrets-gate-is-not-full 0 "$(full_of "$(plan shared/lib/secrets-gate.sh)")"
out="$(plan shared/lib/host/pause.sh)"
t plan-the-pause-shell-plans-its-callers "cli-lifecycle,cli-reset,floor-no-browser,host-tick" "$(suites_of "$out")"
# run.sh's parts (#1066) sit above the floor's catch-all, so first match reaches them.
for p in fleet-floor/test/lib.sh fleet-floor/test/parts/collector.sh fleet-floor/test/parts/page-live.sh; do
  t "plan-the-floor-test-parts-run-their-suites[$p]" "common,floor-no-browser" "$(suites_of "$(plan "$p")")"
done
# The engine database (L0, #1085) sits on server.py's import path once a
# lane wires it: its row covers server.py's suites (C12).
out="$(plan fleet-floor/server/floor/enginedb.py)"
t plan-the-engine-database-plans-the-servers-suites "cli-config,cli-host,floor-no-browser,maintain" "$(suites_of "$out")"
out="$(plan fleet-floor/server/floor/inflight.py)"
t plan-the-rest-of-the-floor-is-the-floors "floor-no-browser" "$(suites_of "$out")"
# The day-one contract (#1085, L0) sits on server.py's import path: its row
# covers server.py's suites and the bus's (C12), above the floor's catch-all.
out="$(plan fleet-floor/server/floor/contract/roles.py)"
t plan-the-contract-plans-the-servers-suites "bus,cli-config,cli-host,floor-no-browser,maintain" "$(suites_of "$out")"
out="$(plan fleet-floor/test/contract.py)"
t plan-the-contract-test-is-the-floors "floor-no-browser" "$(suites_of "$out")"
# The area registry and each area module are on server.py's import path (C12).
for m in areas board leases dispatch jobrec findings strategies trail goals proposals rulings memory; do
  t "plan-an-area-module-plans-the-servers-suites[$m]" "cli-config,cli-host,floor-no-browser,maintain" \
    "$(suites_of "$(plan "fleet-floor/server/floor/$m.py")")"
done
# run-suite.sh refuses an id it does not know and names it.
t run-suite-refuses-an-unknown-id 2 "$("$HERE/run-suite.sh" no-such-suite >/dev/null 2>&1; echo $?)"
echo "passed $PASS, failed $FAIL"
[ "$FAIL" -eq 0 ]
