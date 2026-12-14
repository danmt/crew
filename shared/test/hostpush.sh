#!/usr/bin/env bash
# shared/test/hostpush.sh — a member's pushes and GitHub writes done by the
# host (#1024 PR 2), end to end with no box and no GitHub: "GitHub" is a
# directory of bare repositories (CREW_PUSH_GITHUB), the host's copy a
# mirror clone of one, and gh a stub.
#
# The engine half (fleet-floor/server/floor/hostpush.py and ghwrite.py: the
# forms, the fork resolved as the member, the bundle over the door, each
# write checked as the member, the argv the host builds) is
# fleet-floor/test/hostwrite.py; this suite runs it, then:
#   - shared/lib/host/push-recv.sh on real repositories: a scratch clone and
#     never the copy, the bundle verified (its header, its one head, every
#     prerequisite, every object), the force rule, the secrets gate on
#     exactly what the fork lacks, the ready-PR rule, the lease;
#   - the shim's write parsing (shared/bin/crew-gh.sh --parse);
#   - pushes the whole way round: the REAL `git push fork` through
#     git-remote-crew (shared/bin/crew-push.sh), the REAL crew-post.sh and
#     watcher, the REAL floor/bus.py and hostpush.py, the bundle taken over a
#     local stand-in for the box's door; and the pre-push hook's redirect.
# shellcheck source=shared/test/lib.sh
source "$(dirname "$0")/lib.sh"

TMP="$(mktemp -d)"
trap 'chmod -R u+w "$TMP" 2>/dev/null; rm -rf "$TMP"' EXIT
unset CREW_CONFIG_DIR CREW_EXPECT_OPERATOR_CONFIG CREW_CREDENTIALS_DIR GH_TOKEN GITHUB_TOKEN
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0
export GIT_AUTHOR_NAME=bot GIT_AUTHOR_EMAIL=bot@example.com GIT_COMMITTER_NAME=bot GIT_COMMITTER_EMAIL=bot@example.com
RECV="$SHARED/lib/host/push-recv.sh"
ZERO=0000000000000000000000000000000000000000

# --- the engine half ----------------------------------------------------------
if out="$(python3 "$ROOT/fleet-floor/test/hostwrite.py" 2>&1)"; then r=ok; else r=FAILED; printf '%s\n' "$out" | grep '^FAIL'; fi
t engine-suite ok "$r"
t engine-suite-ran-its-assertions 1 "$(grep -c '^hostwrite: passed [1-9][0-9]*, failed 0$' <<<"$out")"

# --- "GitHub", the host's copy, the box ---------------------------------------
GH="$TMP/github"
git init -q --bare -b main "$GH/acme/app.git"
git init -q -b main "$TMP/seed"
printf 'hello\n' >"$TMP/seed/README"
git -C "$TMP/seed" add README && git -C "$TMP/seed" commit -qm seed && git -C "$TMP/seed" push -q "$GH/acme/app.git" main
git clone -q --bare "$GH/acme/app.git" "$GH/bot-one/app.git"
STATE="$TMP/state"
M="$STATE/mirrors/f1/acme/app.git"
git clone -q --mirror "$GH/acme/app.git" "$M"
mkdir -p "$TMP/ghbin"
cat >"$TMP/ghbin/gh" <<STUB
#!/usr/bin/env bash
printf '%s\n' "\$*" >>"$TMP/gh.log"
case "\$*" in
  *"pr list"*) cat "$TMP/prs.json" 2>/dev/null || echo '[]' ;;
  *"repos/bot-one/app") echo '{"fork":true,"full_name":"bot-one/app","default_branch":"main","owner":{"login":"bot-one"},"parent":{"full_name":"acme/app"}}' ;;
  *) echo '{}' ;;
esac
STUB
chmod +x "$TMP/ghbin/gh"
BOX="$TMP/box"
git clone -q "$GH/acme/app.git" "$BOX"
git -C "$BOX" remote add fork "$GH/bot-one/app.git"
git -C "$BOX" fetch -q fork
fork_sha() { git --git-dir="$GH/bot-one/app.git" rev-parse -q --verify "refs/heads/$1" 2>/dev/null || echo none; }
mirror_state() { git -C "$M" for-each-ref --format='%(objectname) %(refname)'; find "$M/objects" -type f | sort | md5sum; }

# bundle SHA [EXCLUDE…] — what crew-push.sh sends: refs/crew-push/<nonce> at
# SHA, less what the box's origin and fork tracking refs hold.
NONCE=0123456789abcdef0123456789abcdef
bundle() {
  local sha="$1"; shift
  git -C "$BOX" update-ref "refs/crew-push/$NONCE" "$sha"
  { echo "refs/crew-push/$NONCE"; git -C "$BOX" for-each-ref --format='^%(objectname)' refs/remotes/origin/ refs/remotes/fork/; printf '%s\n' "$@"; } \
    | git -C "$BOX" bundle create -q "$TMP/in.bundle" --stdin 2>/dev/null
  git -C "$BOX" update-ref -d "refs/crew-push/$NONCE"
}
# recv BRANCH HEAD [BASE] [FORCE] — push-recv.sh's verdict on $TMP/in.bundle.
recv() {
  local w; w="$(mktemp -d "$TMP/work.XXXXXX")"
  cp "$TMP/in.bundle" "$w/in.bundle" 2>/dev/null || : >"$w/in.bundle"
  PATH="$TMP/ghbin:$PATH" CREW_PUSH_GITHUB="$GH" CREW_PUSH_TOKEN=tok GH_TOKEN=tok READY_PUSH_RECHECK_SECONDS=0 \
    bash "$RECV" "$M" "$w" "$w/in.bundle" b1 "m$RANDOM" acme/app bot-one/app main "$1" "$2" "${3:--}" "${4:-0}" \
      "$(stat -c %s "$w/in.bundle")" 2>"$TMP/recv.err" | tail -1
  rm -rf "$w"
}
commit() { # FILE TEXT — one commit in the box, its sha
  printf '%s\n' "$2" >"$BOX/$1"; git -C "$BOX" add -A && git -C "$BOX" commit -qm "${3:-change $1}"; git -C "$BOX" rev-parse HEAD
}

# --- push-recv.sh ---------------------------------------------------------------
before="$(mirror_state)"
git -C "$BOX" checkout -qb fix-1
c1="$(commit a.txt one)"
bundle "$c1"
t recv-new-branch "pushed $c1" "$(recv fix-1 "$c1")"
t recv-new-branch-on-fork "$c1" "$(fork_sha fix-1)"
c2="$(commit a.txt two)"
bundle "$c2"
t recv-fast-forward "pushed $c2" "$(recv fix-1 "$c2")"
t recv-same-head-again "pushed $c2" "$(recv fix-1 "$c2")"
git -C "$BOX" fetch -q fork
# A rewritten head: only with force, and then only on the base the box saw.
git -C "$BOX" reset -q --hard HEAD~1
c3="$(commit a.txt three)"
bundle "$c3"
t recv-non-ff-refused "refused non-fast-forward" "$(recv fix-1 "$c3" | cut -d: -f1)"
t recv-non-ff-wrong-base-refused "refused stale" "$(recv fix-1 "$c3" "$c1" 1 | cut -d: -f1)"
t recv-non-ff-forced "pushed $c3" "$(recv fix-1 "$c3" "$c2" 1)"
t recv-forced-on-fork "$c3" "$(fork_sha fix-1)"
# A lease holds on a forced fast-forward too, and the zero id says "absent".
c3b="$(commit a.txt three-b)"
bundle "$c3b"
t recv-ff-forced-lease-held "refused stale" "$(recv fix-1 "$c3b" "$c1" 1 | cut -d: -f1)"
t recv-lease-absent-but-there "refused stale" "$(recv fix-1 "$c3b" "$ZERO" 1 | cut -d: -f1)"
t recv-lease-absent-and-absent "pushed $c3b" "$(recv fix-new "$c3b" "$ZERO" 1)"
t recv-ff-forced-lease-right "pushed $c3b" "$(recv fix-1 "$c3b" "$c3" 1)"
git -C "$BOX" fetch -q fork
t recv-default-branch-refused "refused branch" "$(recv main "$c3" | cut -d: -f1)"
t recv-bad-branch-refused "refused branch" "$(recv 'a..b' "$c3" | cut -d: -f1)"
t recv-flag-branch-refused "refused branch" "$(recv '--upload-pack=x' "$c3" | cut -d: -f1)"
# A secret: refused by name, never said; the fork untouched.
git -C "$BOX" checkout -qb leak
commit config.txt "token=ghp_$(printf 'Ab1%.0s' {1..12})" >/dev/null
s2="$(commit config.txt "token=removed")"
bundle "$s2"
out="$(recv leak "$s2")"
t recv-secret-in-history-refused "refused secrets" "$(cut -d: -f1 <<<"$out")"
t recv-secret-never-said 0 "$(grep -c 'ghp_' <<<"$out")"
t recv-secret-names-where "yes" "$(grep -q 'config.txt' <<<"$out" && echo yes || echo "no: $out")"
t recv-secret-not-on-fork none "$(fork_sha leak)"
git -C "$BOX" checkout -q fix-1
git -C "$BOX" branch -qD leak
# The bundle is read, never trusted.
c4="$(commit b.txt four)"
bundle "$c4"
t recv-head-mismatch-refused "refused bundle" "$(recv fix-1 "$c2" | cut -d: -f1)"
git -C "$BOX" update-ref refs/heads/extra "$c4"
git -C "$BOX" update-ref "refs/crew-push/$NONCE" "$c4"
git -C "$BOX" bundle create -q "$TMP/in.bundle" "refs/crew-push/$NONCE" refs/heads/extra "^$c3" 2>/dev/null
git -C "$BOX" update-ref -d "refs/crew-push/$NONCE"; git -C "$BOX" branch -qD extra
t recv-two-heads-refused "refused bundle" "$(recv fix-1 "$c4" | cut -d: -f1)"
git -C "$BOX" update-ref "refs/heads/$NONCE" "$c4"
git -C "$BOX" bundle create -q "$TMP/in.bundle" "refs/heads/$NONCE" "^$c3" 2>/dev/null
git -C "$BOX" branch -qD "$NONCE"
t recv-other-ref-name-refused "refused bundle" "$(recv fix-1 "$c4" | cut -d: -f1)"
bundle "$c4"
head -c "$(( $(stat -c %s "$TMP/in.bundle") - 20 ))" "$TMP/in.bundle" >"$TMP/cut" && mv "$TMP/cut" "$TMP/in.bundle"
t recv-truncated-refused "refused bundle" "$(recv fix-1 "$c4" | cut -d: -f1)"
printf 'not a bundle\n' >"$TMP/in.bundle"
t recv-not-a-bundle-refused "refused bundle" "$(recv fix-1 "$c4" | cut -d: -f1)"
# A box that leaves out a commit neither the copy nor the fork holds.
c5="$(commit b.txt five)"
bundle "$c5" "^$c4"
t recv-missing-prerequisite-refused "refused bundle" "$(recv fix-1 "$c5" | cut -d: -f1)"
t recv-missing-prerequisite-says-resend yes "$(recv fix-1 "$c5" | grep -q 'needs commits' && echo yes || echo no)"
bundle "$c5"
t recv-whole-delta-pushed "pushed $c5" "$(recv fix-1 "$c5")"
# Nothing sent: only a head the copy or the fork already holds.
rm -f "$TMP/in.bundle"
t recv-empty-known-head "pushed $c5" "$(recv fix-2 "$c5")"
t recv-empty-unknown-head-refused "refused bundle" "$(recv fix-3 "$(printf 'c%.0s' {1..40})" | cut -d: -f1)"
# The ready-PR rule, as the member reads it.
git -C "$BOX" fetch -q fork
c6="$(commit b.txt six)"
bundle "$c6"
printf '[{"number":12,"isDraft":false,"headRepository":{"name":"app"},"headRepositoryOwner":{"login":"bot-one"}}]\n' >"$TMP/prs.json"
out="$(recv fix-1 "$c6")"
t recv-ready-pr-refused "refused ready" "$(cut -d: -f1 <<<"$out")"
t recv-ready-pr-names-it yes "$(grep -q 'acme/app#12 is READY' <<<"$out" && echo yes || echo "no: $out")"
t recv-ready-asked-as-member yes "$(grep -q 'pr list -R acme/app --state open --head fix-1' "$TMP/gh.log" && echo yes || echo no)"
rm -f "$TMP/prs.json"
t recv-draft-pr-pushed "pushed $c6" "$(recv fix-1 "$c6")"
# The host's copy is never written.
t recv-copy-untouched "$before" "$(mirror_state)"
t recv-quarantine-never-in-copy 0 "$(git -C "$M" for-each-ref refs/crew-push | grep -c .)"
t recv-scratch-gone 0 "$(find "$TMP" -maxdepth 1 -name 'work.*' | grep -c .)"

# --- the shim's writes -----------------------------------------------------------
SHIM="$SHARED/bin/crew-gh.sh"
mkdir -p "$TMP/cwd" && git init -q -b feat/9 "$TMP/cwd"
git -C "$TMP/cwd" config crew.fork-upstream acme/app
git -C "$TMP/cwd" config crew.fork-repository bot-one/app
parse() { (cd "$TMP/cwd" && DUTY_DIR="$TMP/nowhere" bash "$SHIM" --parse "$@") 2>&1 || echo pass; }
t parse-pr-create 'write pr-create {"repo":"acme/app","branch":"feat/9","title":"T","body":"B"}' \
  "$(parse pr create --draft --title T --body B)"
t parse-pr-create-base-head 'write pr-create {"repo":"acme/app","branch":"x","title":"T","body":"","base":"dev"}' \
  "$(parse pr create -t T -B dev -H bot-one:x)"
printf 'from file\n' >"$TMP/body.md"
t parse-pr-create-body-file 'write pr-create {"repo":"acme/app","branch":"feat/9","title":"T","body":"from file"}' \
  "$(parse pr create -t T -F "$TMP/body.md")"
t parse-pr-ready 'write pr-ready {"repo":"acme/app","pr":12}' "$(parse pr ready 12)"
t parse-pr-ready-undo 'write pr-draft {"repo":"acme/app","pr":12}' "$(parse pr ready 12 -R acme/app --undo)"
t parse-pr-comment 'write comment {"repo":"acme/app","number":3,"body":"hi"}' "$(parse pr comment 3 --body hi)"
t parse-issue-comment 'write comment {"repo":"acme/app","number":3,"body":"x"}' "$(parse issue comment 3 -b x)"
t parse-pr-edit 'write pr-edit {"repo":"acme/app","pr":4,"title":"New"}
write label-add {"repo":"acme/app","number":4,"labels":["rerun-owed"]}
write review-request {"repo":"acme/app","pr":4,"reviewers":["a","b"]}' \
  "$(parse pr edit 4 --title New --add-label rerun-owed --add-reviewer a,b)"
t parse-issue-edit-label 'write label-add {"repo":"acme/app","number":7,"labels":["state:needs-human"]}' \
  "$(parse issue edit 7 -R acme/app --add-label state:needs-human)"
t parse-claim 'write issue-claim {"repo":"acme/app","number":5,"action":"claim"}' \
  "$(parse issue edit 5 -R acme/app --add-assignee bot-one --remove-label ready --add-label claimed)"
t parse-withdraw 'write issue-claim {"repo":"acme/app","number":5,"action":"withdraw"}' \
  "$(parse issue edit 5 -R acme/app --remove-assignee bot-one)"
t parse-restore 'write issue-claim {"repo":"acme/app","number":5,"action":"restore"}' \
  "$(parse issue edit 5 -R acme/app --remove-label claimed --add-label ready)"
t parse-api-comment 'write comment {"repo":"acme/app","number":3,"body":"b=c"}' \
  "$(parse api repos/acme/app/issues/3/comments -X POST -f 'body=b=c')"
t parse-api-review-request 'write review-request {"repo":"acme/app","pr":3,"reviewers":["human"]}' \
  "$(parse api repos/acme/app/pulls/3/requested_reviewers -f 'reviewers[]=human')"
t parse-api-pr-body 'write pr-edit {"repo":"acme/app","pr":3,"body":"round log"}' \
  "$(cd "$TMP/cwd" && printf '{"body":"round log"}' | DUTY_DIR="$TMP/nowhere" bash "$SHIM" --parse api -X PATCH repos/acme/app/pulls/3 --input -)"
# Everything else still runs the box's own gh (refused from #1024's PR 3).
t parse-claim-odd-shape pass "$(parse issue edit 5 --add-assignee x --add-label ready)"
t parse-issue-edit-title pass "$(parse issue edit 5 --title x)"
t parse-pr-close pass "$(parse pr close 5)"
t parse-pr-merge pass "$(parse pr merge 5)"
t parse-pr-create-fill pass "$(parse pr create --fill)"
t parse-pr-create-no-title pass "$(parse pr create --body x)"
t parse-api-file-body pass "$(parse api repos/acme/app/issues/3/comments -F body=@/etc/passwd)"
t parse-api-other-field pass "$(parse api repos/acme/app/issues/3/comments -f body=x -f extra=y)"
t parse-api-delete-ref pass "$(parse api -X DELETE repos/acme/app/git/refs/heads/x)"
t parse-api-input-file pass "$(parse api -X PATCH repos/acme/app/pulls/3 --input body.json)"
t parse-api-input-other-key pass "$(cd "$TMP/cwd" && printf '{"base":"x"}' | DUTY_DIR="$TMP/nowhere" bash "$SHIM" --parse api -X PATCH repos/acme/app/pulls/3 --input - 2>&1 || echo pass)"
t parse-review-verdict pass "$(parse api repos/acme/app/pulls/3/reviews -X POST -f event=APPROVE)"
t parse-notifications pass "$(parse api -X PATCH notifications/threads/9)"

# --- the whole way round ---------------------------------------------------------
CONF="$TMP/conf"
mkdir -p "$CONF/credentials/entries/gh--bot-one"
printf 'b1 claude builder creds=gh:bot-one\n' >"$CONF/fleet.roster"
printf 'HOST_MIRROR=1\nFLEET_REPO=acme/app\n' >"$CONF/fleet.conf"
printf 'ghp_MEMBER' >"$CONF/credentials/entries/gh--bot-one/secret"
printf 'svc=gh\nlogin=bot-one\n' >"$CONF/credentials/entries/gh--bot-one/meta"
export CREW_CONFIG_DIR="$CONF" CREW_FLOOR_STORE="$TMP/fleet.sqlite" PYTHONPATH="$ROOT/fleet-floor/server"
export CREW_BUS_POLL_S=0.2 CREW_BUS_RESCAN_S=1 CREW_GHREAD_GH="$TMP/ghbin/gh" CREW_PUSH_GITHUB="$GH"
export CREW_PUSH_PATH="$TMP/ghbin:/usr/local/bin:/usr/bin:/bin" CREW_PUSH_READY_RECHECK_S=0
DUTY="$TMP/duty-b1"
mkdir -p "$DUTY/bin" "$DUTY/conf" "$DUTY/.gh-shim"
for f in crew-push.sh crew-post.sh crew-outbox-watch.sh; do ln -s "$SHARED/bin/$f" "$DUTY/bin/$f"; done
ln -s "$SHARED/bin/crew-push.sh" "$DUTY/.gh-shim/git-remote-crew"
cp "$CONF/fleet.conf" "$DUTY/conf/fleet.conf"
cat >"$TMP/harness.py" <<'PY'
import os, sys, time
from floor import bus, hostpush
tmp, until, state = sys.argv[1], sys.argv[2], sys.argv[3]
hostpush.register()
hostpush.emit_command = lambda box, nonce: ["env", "DUTY_DIR=%s/duty-%s" % (tmp, box), "bash", "--noprofile",
                                            "--norc", "-c", hostpush.EMIT_SCRIPT, nonce]
real = hostpush.answer
hostpush.answer = lambda box, mid, msg, **k: real(box, mid, msg, mirror_base=state, fleet="f1", **k)
b = bus.Bus(members=lambda: ["b1"],
            command=lambda box: ["env", "DUTY_DIR=%s/duty-%s" % (tmp, box), "bash",
                                 "%s/duty-%s/bin/crew-outbox-watch.sh" % (tmp, box)],
            roles_for=lambda box: ["builder"], on_accept=[hostpush.on_message]).start()
deadline = time.time() + 150
while time.time() < deadline and not os.path.exists(until):
    time.sleep(0.2)
b.stop()
PY
python3 "$TMP/harness.py" "$TMP" "$TMP/done" "$STATE" 2>"$TMP/harness.err" &
harness=$!
git -C "$BOX" config crew.fork-upstream acme/app
git -C "$BOX" config crew.fork-repository bot-one/app
git -C "$BOX" config remote.fork.pushurl crew::bot-one/app
git -C "$BOX" fetch -q fork
inbox() { DUTY_DIR="$DUTY" PATH="$DUTY/.gh-shim:$PATH" CREW_PUSH_WAIT_S=60 "$@"; }
git -C "$BOX" checkout -qb feat-e2e
e1="$(commit e.txt e2e-one)"
out="$(inbox git -C "$BOX" push -u fork feat-e2e 2>&1)"; rc=$?
t e2e-git-push-lands "0 $e1" "$rc $(fork_sha feat-e2e)"
t e2e-tracking-set "fork/feat-e2e" "$(git -C "$BOX" rev-parse --abbrev-ref 'feat-e2e@{upstream}' 2>/dev/null)"
t e2e-said-through-host yes "$(grep -q 'pushed .* (through the host)' <<<"$out" && echo yes || echo "no: $out")"
t e2e-bundle-gone 0 "$(find "$DUTY/push" -name '*.bundle' 2>/dev/null | grep -c .)"
e2="$(commit e.txt e2e-two)"
out="$(inbox git -C "$BOX" push 2>&1)"; rc=$?
t e2e-plain-push-to-upstream "0 $e2" "$rc $(fork_sha feat-e2e)"
git -C "$BOX" commit -q --amend -m "amended"
e3="$(git -C "$BOX" rev-parse HEAD)"
inbox git -C "$BOX" push fork feat-e2e >/dev/null 2>&1; rc=$?
t e2e-non-ff-stopped-by-git "1 $e2" "$rc $(fork_sha feat-e2e)"
out="$(inbox git -C "$BOX" push --force-with-lease fork feat-e2e 2>&1)"; rc=$?
t e2e-force-with-lease "0 $e3" "$rc $(fork_sha feat-e2e)"
e4="$(commit secret.env "AWS=AKIA2E0A8F3B244C9986")"
out="$(inbox git -C "$BOX" push --no-verify fork feat-e2e 2>&1)"; rc=$?
t e2e-secret-refused-even-no-verify "1 $e3" "$rc $(fork_sha feat-e2e)"
t e2e-secret-said-by-gate yes "$(grep -q 'refused secrets' <<<"$out" && echo yes || echo "no: $out")"
t e2e-secret-recorded 1 "$(grep -c ' PUSH REFUSED check=host-secrets ' "$DUTY/duty.log" 2>/dev/null)"
t e2e-secret-never-recorded 0 "$(grep -c 'AKIA' "$DUTY/duty.log" 2>/dev/null)"
t e2e-commits-kept "$e4" "$(git -C "$BOX" rev-parse HEAD)"
git -C "$BOX" reset -q --hard "$e3"
out="$(inbox bash "$SHARED/bin/crew-push.sh" -C "$BOX" feat-by-hand 2>/dev/null)"; rc=$?
t e2e-by-hand "0 pushed $e3 $e3" "$rc $out $(fork_sha feat-by-hand)"
t e2e-by-hand-tracking "$e3" "$(git -C "$BOX" rev-parse -q --verify refs/remotes/fork/feat-by-hand)"
out="$(inbox bash "$SHARED/bin/crew-push.sh" -C "$BOX" main 2>/dev/null)"; rc=$?
t e2e-default-branch-refused "1 refused host" "$rc $(cut -d: -f1 <<<"$out")"
t e2e-emit-bad-nonce 2 "$(DUTY_DIR="$DUTY" bash "$SHARED/bin/crew-push.sh" --emit ../x 2>/dev/null; echo $?)"
t e2e-emit-none 3 "$(DUTY_DIR="$DUTY" bash "$SHARED/bin/crew-push.sh" --emit "$NONCE" 2>/dev/null; echo $?)"
# The pre-push hook: a crew:: push is the host's to gate; a push straight
# to the member's fork goes through the host; anywhere else is refused.
HOOK=(bash "$SHARED/bin/push-gate.sh" --hook pre-push "$TMP/nohooks")
hook() { (cd "$BOX" && DUTY_DIR="$DUTY" CONF_DIR="$DUTY/conf" CREW_PUSH_WAIT_S=60 "${HOOK[@]}" "$@"); }
e5="$(commit e.txt e2e-five)"
t hook-crew-url-passes 0 "$(hook fork crew::bot-one/app <<<"refs/heads/feat-e2e $e5 refs/heads/feat-e2e $e3" >/dev/null 2>&1; echo $?)"
t hook-crew-url-sends-nothing "$e3" "$(fork_sha feat-e2e)"
out="$(hook https://github.com/bot-one/app.git https://github.com/bot-one/app.git <<<"refs/heads/feat-e2e $e5 refs/heads/feat-e2e $e3" 2>&1)"; rc=$?
t hook-direct-redirected "1 $e5" "$rc $(fork_sha feat-e2e)"
t hook-direct-says-landed yes "$(grep -q 'pushed through the host: feat-e2e' <<<"$out" && echo yes || echo "no: $out")"
out="$(hook https://github.com/acme/app.git https://github.com/acme/app.git <<<"refs/heads/x $e5 refs/heads/x $ZERO" 2>&1)"; rc=$?
t hook-elsewhere-refused "1 none" "$rc $(git --git-dir="$GH/acme/app.git" rev-parse -q --verify refs/heads/x || echo none)"
t hook-elsewhere-says-why yes "$(grep -q 'only to your fork' <<<"$out" && echo yes || echo "no: $out")"
printf 'HOST_MIRROR=\n' >"$DUTY/conf/fleet.conf"
out="$(hook fork crew::bot-one/app <<<"refs/heads/feat-e2e $e5 refs/heads/feat-e2e $e3" 2>&1)"
t hook-switch-off-checks-run yes "$(grep -q 'crew push gate' <<<"$out" && echo yes || echo "no: $out")"
: >"$TMP/done"
wait "$harness"
t e2e-harness-quiet "" "$(grep -E 'Traceback|Error' "$TMP/harness.err" | head -3)"

suite_finish
