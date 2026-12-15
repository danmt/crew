#!/usr/bin/env bash
# shared/test/push-gate.sh — the push gate (#1006): every git push a session
# runs reads what it would publish with the builder's secrets gate first.
#
# Real git against bare remotes on disk, real hooks, the session environment
# run_session itself builds. "GitHub" is a directory: the suite's own global
# git config rewrites https://github.com/ to $TMP/gh/ (url.insteadOf), so the
# upstream fetch runs for real and offline. Tokens are assembled at run time
# so this file holds no token shape itself.
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
# A session's gate environment, as if this suite ran inside one: the harness
# must take it away (asserted below).
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/nonexistent/session-hooks
# shellcheck source=shared/test/lib.sh
source "$HERE/lib.sh"
TMP="$(mktemp -d)"
trap 'chmod -R u+w "$TMP" 2>/dev/null; rm -rf "$TMP"' EXIT
unset CREW_CONFIG_DIR CREW_EXPECT_OPERATOR_CONFIG
export XDG_CONFIG_HOME="$TMP/xdg-empty"
mkdir -p "$XDG_CONFIG_HOME"
export DUTY_DIR="$TMP/duty"
mkdir -p "$DUTY_DIR/logs"
export HOME="$TMP/home"
mkdir -p "$HOME" "$TMP/gh"
export GIT_CONFIG_NOSYSTEM=1
git config --global user.email gate@example.invalid
git config --global user.name gate
git config --global init.defaultBranch main
git config --global "url.$TMP/gh/.insteadOf" https://github.com/
# shellcheck source=shared/lib/common.sh
source "$SHARED/lib/common.sh"
# shellcheck source=shared/lib/duty-builder.sh
source "$SHARED/lib/duty-builder.sh"
LOG_DIR="$DUTY_DIR/logs"

t harness-drops-the-session-git-env "unset:" "${GIT_CONFIG_COUNT-unset}:${GIT_CONFIG_VALUE_0-}"

pg_rand() { head -c 400 /dev/urandom | tr -dc 'A-Za-z0-9' | head -c "$1"; }
PG_TOKEN="gh""p_$(pg_rand 36)"
PG_ZERO="gh""p_000000000000000000000000000000000000"
PG_HOOKS="$DUTY_DIR/.push-gate/hooks"
PG_GATE="$(readlink -f "$SHARED/bin/push-gate.sh")"
cp "$PG_GATE" "$TMP/gate.orig"
# pg_hook_ok NAME — DIR's file for NAME is the gate's own: a plain read-only
# file that calls the gate for that hook.
pg_hook_ok() {
  [ -f "$PG_HOOKS/$1" ] && [ ! -L "$PG_HOOKS/$1" ] && [ "$(stat -c %a "$PG_HOOKS/$1")" = 555 ] \
    && grep -qF -- "--hook $1 " "$PG_HOOKS/$1" && echo ok || echo BAD
}

# --- the session environment ---------------------------------------------------
_session_push_gate_env; rc=$?
t env-laid-down 0 "$rc"
t env-count GIT_CONFIG_COUNT=1 "${_SESSION_GATE_ENV[0]:-}"
t env-key GIT_CONFIG_KEY_0=core.hooksPath "${_SESSION_GATE_ENV[1]:-}"
t env-value "GIT_CONFIG_VALUE_0=$PG_HOOKS" "${_SESSION_GATE_ENV[2]:-}"
t env-pre-push-hook-is-the-gates ok "$(pg_hook_ok pre-push)"
t env-pre-push-hook-calls-the-gate 1 "$(grep -cF "$PG_GATE" "$PG_HOOKS/pre-push")"
t env-hooks-are-no-links 0 "$(find "$PG_HOOKS" -mindepth 1 -type l | wc -l)"
t env-hooks-dir-read-only 555 "$(stat -c %a "$PG_HOOKS")"
t env-no-post-index-change-link no "$([ -e "$PG_HOOKS/post-index-change" ] && echo yes || echo no)"
t env-no-reference-transaction-link no "$([ -e "$PG_HOOKS/reference-transaction" ] && echo yes || echo no)"
# The engine's own GIT_CONFIG_* entries are kept, and ours goes after them.
GIT_CONFIG_COUNT=2 _session_push_gate_env
t env-appends-after-the-engines-own "GIT_CONFIG_COUNT=3 GIT_CONFIG_KEY_2=core.hooksPath" \
  "${_SESSION_GATE_ENV[0]} ${_SESSION_GATE_ENV[1]}"
_session_push_gate_env
PG_ENV=("${_SESSION_GATE_ENV[@]}")

# A session runs with it: run_session's own dispatch, its git asked.
PG_SW="$TMP/session-work"; mkdir -p "$PG_SW"
BOT_CLI_CMD=(bash -c 'git config --get core.hooksPath; git config --show-scope --get core.hooksPath')
PG_ALERTS="$TMP/alerts"; : >"$PG_ALERTS"
alert() { printf '%s\n' "$1" >>"$PG_ALERTS"; }
pg_out="$(run_session build fixture/gate "$PG_SW" 10 prompt)"
pg_log="$(sed -n 's/.*SESSION START .* log=\([^ ]*\) .*/\1/p' <<<"$pg_out" | head -1)"
t session-git-sees-the-gate "$PG_HOOKS" "$(head -1 "$pg_log" 2>/dev/null)"
t session-gate-outranks-config-files 1 "$(grep -c "^command	$PG_HOOKS$" "$pg_log" 2>/dev/null)"

# A hook installer inside a session writes through `git rev-parse --git-path
# hooks`, which is the gate's directory: it is refused there.
git init -q "$TMP/installer"
PG_INST_PATH="$(cd "$TMP/installer" && env "${PG_ENV[@]}" git rev-parse --git-path hooks)"
t installer-hooks-path-is-the-gate "$PG_HOOKS" "$PG_INST_PATH"
# shellcheck disable=SC2016  # expanded by the inner sh, as an installer would
(cd "$TMP/installer" && env "${PG_ENV[@]}" sh -c 'printf "#!/bin/sh\nexit 0\n" >"$(git rev-parse --git-path hooks)/pre-push"') 2>/dev/null
t installer-cannot-replace-pre-push ok "$(pg_hook_ok pre-push)"
t installer-cannot-write-through-to-the-gate same "$(cmp -s "$PG_GATE" "$TMP/gate.orig" && echo same || echo CHANGED)"

# One that got through anyway (a hand that chmods): the next session is
# refused, said and alerted, what was there is moved aside and kept, and the
# gate is whole again for the session after.
chmod u+w "$PG_HOOKS"
rm -f "$PG_HOOKS/pre-push"; printf '#!/bin/sh\nexit 0\n' >"$PG_HOOKS/pre-push"; chmod +x "$PG_HOOKS/pre-push"
printf '#!/bin/sh\n' >"$PG_HOOKS/post-receive"
RUN_SESSION_RC=0
run_session build fixture/tampered "$PG_SW" 10 prompt >"$TMP/tampered.out"
t tampered-session-skipped 1 "$(grep -c 'SESSION SKIP kind=build key=fixture/tampered reason=push-gate' "$TMP/tampered.out")"
t tampered-session-never-starts 0 "$(grep -c 'SESSION START' "$TMP/tampered.out")"
t tampered-session-rc-75 75 "$RUN_SESSION_RC"
t tampered-session-alerted 1 "$(grep -c 'push gate hooks were not sound.*moved aside' "$PG_ALERTS")"
PG_ASIDE="$(find "$DUTY_DIR/.push-gate/displaced" -mindepth 1 -maxdepth 1 -type d | head -1)"
t tampered-hooks-kept-aside "1 present" "$(grep -c 'exit 0' "$PG_ASIDE/pre-push" 2>/dev/null) $([ -e "$PG_ASIDE/post-receive" ] && echo present)"
t tampered-gate-restored "ok 555" "$(pg_hook_ok pre-push) $(stat -c %a "$PG_HOOKS")"
t tampered-gate-no-stranger 16 "$(find "$PG_HOOKS" -mindepth 1 | wc -l)"
pg_out="$(run_session build fixture/after "$PG_SW" 10 prompt)"
t after-repair-session-runs 1 "$(grep -c 'SESSION START kind=build key=fixture/after' <<<"$pg_out")"
# Odd names are moved aside whole, and nothing else with them.
chmod u+w "$PG_HOOKS"; : >"$PG_HOOKS/my hook"; : >"$PG_HOOKS/*"; chmod 0555 "$PG_HOOKS"
PG_REP="$(bash "$PG_GATE" --install "$PG_HOOKS")"; rc=$?
t odd-names-repaired 2 "$rc"
PG_ASIDE2="$(dirname "$(find "$DUTY_DIR/.push-gate/displaced" -name 'my hook' | head -1)")"
t odd-names-moved-whole "2 yes yes" "$(find "$PG_ASIDE2" -mindepth 1 | wc -l) $([ -e "$PG_ASIDE2/my hook" ] && echo yes) $([ -e "$PG_ASIDE2/*" ] && echo yes)"
t odd-names-gate-whole "16 555" "$(find "$PG_HOOKS" -mindepth 1 | wc -l) $(stat -c %a "$PG_HOOKS")"
t odd-names-said 1 "$(grep -cF 'my\ hook' <<<"$PG_REP")"
# A repair that fails part-way still leaves the directory read-only.
chmod u+w "$PG_HOOKS"; : >"$PG_HOOKS/stray"; chmod 0555 "$PG_HOOKS"
mv "$DUTY_DIR/.push-gate/displaced" "$TMP/displaced.keep"; : >"$DUTY_DIR/.push-gate/displaced"
bash "$PG_GATE" --install "$PG_HOOKS" >/dev/null; rc=$?
t failed-repair-says-so 1 "$rc"
t failed-repair-stays-read-only 555 "$(stat -c %a "$PG_HOOKS")"
rm -f "$DUTY_DIR/.push-gate/displaced"; mv "$TMP/displaced.keep" "$DUTY_DIR/.push-gate/displaced"
bash "$PG_GATE" --install "$PG_HOOKS" >/dev/null
# Empty set-asides go at the next install; full ones stay.
mkdir -p "$DUTY_DIR/.push-gate/displaced/empty-one"
bash "$PG_GATE" --install "$PG_HOOKS" >/dev/null
t empty-displaced-removed no "$([ -e "$DUTY_DIR/.push-gate/displaced/empty-one" ] && echo yes || echo no)"
t full-displaced-kept yes "$([ -e "$PG_ASIDE2/my hook" ] && echo yes || echo no)"
# The install sweeps the gate's stale refs in the box's main clones.
git init -q "$DUTY_DIR/work/r"; git -C "$DUTY_DIR/work/r" commit -q --allow-empty -m x
git -C "$DUTY_DIR/work/r" update-ref refs/crew-push-gate/99-1/t/heads/x HEAD
git -C "$DUTY_DIR/work/r" update-ref refs/crew-push-gate/cache/up/heads/main HEAD
bash "$PG_GATE" --install "$PG_HOOKS" >/dev/null
t install-sweeps-stale-gate-refs "refs/crew-push-gate/cache/up/heads/main" "$(git -C "$DUTY_DIR/work/r" for-each-ref --format='%(refname)' refs/crew-push-gate/)"
# A person at a terminal keeps Ctrl-C on the fetch (--foreground); anything
# else gets a group of its own, killed whole on timeout (tested below).
# The gate's text is read wherever it lives: duty-builder.sh, plus
# secrets-gate.sh once the gate moved there (#1085). One stream, one count.
pg_gate_text=("$SHARED/lib/duty-builder.sh")
[ ! -f "$SHARED/lib/secrets-gate.sh" ] || pg_gate_text+=("$SHARED/lib/secrets-gate.sh")
t fetch-foreground-only-at-a-terminal 1 "$(cat "${pg_gate_text[@]}" | grep -c '^  if \[ -t 2 \]; then$')"
t release-names-the-push-gate 1 "$(grep -c 'refused by its lane (budget, breaker or push gate)' "$SHARED/lib/duty-release.sh")"
# The duty tick verifies too, and says so.
chmod u+w "$PG_HOOKS"; rm -f "$PG_HOOKS/commit-msg"; chmod 0555 "$PG_HOOKS"
: >"$PG_ALERTS"
pg_out="$(push_gate_tick_check)"; rc=$?
t tick-check-finds-the-change 2 "$rc"
t tick-check-warns 1 "$(grep -c 'WARN: push gate: .* had been changed' <<<"$pg_out")"
t tick-check-alerts 1 "$(grep -c "push gate hooks had been changed" "$PG_ALERTS")"
t tick-check-repairs ok "$(pg_hook_ok commit-msg)"
t duty-tick-calls-the-check 1 "$(grep -c '^push_gate_tick_check' "$SHARED/bin/duty.sh")"
# Fail closed: hooks that cannot be laid down launch no session.
PG_DD="$DUTY_DIR"
DUTY_DIR="$TMP/blocked"; mkdir -p "$DUTY_DIR/logs"; : >"$DUTY_DIR/.push-gate"
RUN_SESSION_RC=0 RUN_SESSION_LOG=stale
pg_out="$(run_session build fixture/blocked "$PG_SW" 10 prompt; printf 'rc=%s log=%s\n' "$RUN_SESSION_RC" "$RUN_SESSION_LOG")"
t session-without-the-gate-skipped 1 "$(grep -c 'SESSION SKIP kind=build key=fixture/blocked reason=push-gate' <<<"$pg_out")"
t session-without-the-gate-never-starts 0 "$(grep -c 'SESSION START' <<<"$pg_out")"
t session-without-the-gate-rc-75 "rc=75 log=" "$(tail -1 <<<"$pg_out")"
DUTY_DIR="$PG_DD"
unset -f alert

# --- fixtures --------------------------------------------------------------------
# pg_repo NAME — a bare remote $TMP/NAME.git and a clone $TMP/NAME whose main
# is on it (pushed with no gate). Prints the clone's path.
pg_repo() {
  local d="$TMP/$1"
  git init -q --bare "$d.git"
  git init -q "$d"
  printf 'hello\n' >"$d/README.md"
  git -C "$d" add README.md && git -C "$d" commit -qm init
  git -C "$d" remote add fork "$d.git"
  git -C "$d" push -q fork main 2>/dev/null
  printf '%s\n' "$d"
}
# pg_push DIR ARGS… — `git push ARGS` from DIR as a session runs it; sets
# PG_RC and PG_ERR.
pg_push() {
  local d="$1"; shift
  PG_RC=0
  PG_ERR="$(cd "$d" && env "${PG_ENV[@]}" git push "$@" 2>&1 >/dev/null)" || PG_RC=$?
}
pg_has() { git -C "$1" rev-parse -q --verify "refs/heads/$2" >/dev/null && echo yes || echo no; }
pg_lines() { [ -f "$DUTY_DIR/duty.log" ] || { echo 0; return; }; grep -c " $1 " "$DUTY_DIR/duty.log"; }
pg_commit() { # DIR FILE CONTENT [MESSAGE]
  printf '%s\n' "$3" >"$1/$2"; git -C "$1" add -f -- "$2"; git -C "$1" commit -qm "${4:-$2}"
}

# --- a clean push goes -------------------------------------------------------------
R="$(pg_repo clean)"
git -C "$R" checkout -qb build/1-clean
pg_commit "$R" app.sh code
# A placeholder is not a secret (#993's low-entropy rule).
pg_commit "$R" doc.md "token=$PG_ZERO"
pg_push "$R" -u fork build/1-clean
t clean-push-goes 0 "$PG_RC"
t clean-push-lands yes "$(pg_has "$R.git" build/1-clean)"
t clean-push-records-nothing 0 "$(pg_lines 'PUSH REFUSED')"
t clean-push-keeps-only-its-cache 0 "$(git -C "$R" for-each-ref --format='%(refname)' refs/crew-push-gate/ | grep -cv '^refs/crew-push-gate/cache/')"
t clean-push-caches-the-target yes "$([ "$(git -C "$R" for-each-ref refs/crew-push-gate/cache/ | wc -l)" -gt 0 ] && echo yes || echo no)"
# Stale refs outside the cache (a hook killed mid-run) are swept at the next push.
git -C "$R" update-ref refs/crew-push-gate/123-4/t/heads/x HEAD
pg_commit "$R" more.sh more
pg_push "$R" fork build/1-clean
t stale-gate-refs-swept-at-push 0 "$(git -C "$R" for-each-ref refs/crew-push-gate/123-4/ | wc -l)"
# The cache mirrors the remote: a branch deleted there leaves it.
git -C "$R.git" update-ref -d refs/heads/build/1-clean
pg_push "$R" fork HEAD:refs/heads/third
t cache-prunes-what-the-remote-dropped 0 "$(git -C "$R" for-each-ref --format='%(refname)' refs/crew-push-gate/cache/ | grep -c '/heads/build/1-clean$')"
# The gate's own namespace is never published: a --mirror is blocked.
git init -q --bare "$TMP/mirror.git"
pg_push "$R" --mirror "$TMP/mirror.git"
t mirror-blocked 1 "$PG_RC"
t mirror-says-its-own-refs 1 "$(grep -c 'push BLOCKED by check_own_refs — this push would publish the push gate' <<<"$PG_ERR")"
t mirror-nothing-pushed 0 "$(git -C "$TMP/mirror.git" for-each-ref | wc -l)"
# ... nor by name as the SOURCE of a push (#1006 r3).
pg_cref="$(git -C "$R" for-each-ref --count=1 --format='%(refname)' refs/crew-push-gate/cache/)"
pg_push "$R" fork "$pg_cref:refs/heads/leak"
t own-ref-as-source-blocked 1 "$(grep -c 'push BLOCKED by check_own_refs' <<<"$PG_ERR")"
t own-ref-as-source-not-pushed no "$(pg_has "$R.git" leak)"
# Paths and names that only look like secrets: content decides.
pg_commit "$R" .npmrc 'engine-strict=true'
mkdir -p "$R/scripts"; pg_commit "$R" scripts/credentials-check.sh 'echo checking' 'add check'
mkdir -p "$R/fixtures"; pg_commit "$R" fixtures/cert.pem 'a certificate, no key' 'add fixture'
pg_push "$R" fork HEAD:refs/heads/fix/sk-learn-compatibility-pin
t secret-shaped-paths-with-clean-content-go 0 "$PG_RC"
t sk-like-branch-name-goes yes "$(pg_has "$R.git" fix/sk-learn-compatibility-pin)"

# --- a token anywhere in the unpushed history is refused ------------------------
R="$(pg_repo history)"
git -C "$R" checkout -qb build/2-hist
pg_commit "$R" conf.txt "key=$PG_TOKEN"
git -C "$R" rm -q conf.txt; git -C "$R" commit -qm 'remove it again'
PG_HEAD="$(git -C "$R" rev-parse HEAD)"
pg_push "$R" -u fork build/2-hist
t history-token-refused 1 "$PG_RC"
t history-token-nothing-pushed no "$(pg_has "$R.git" build/2-hist)"
t history-token-names-the-file 1 "$(grep -c 'token-shaped content in: conf.txt' <<<"$PG_ERR")"
t history-token-advice-rewrite 1 "$(grep -c 'rewrite the unpushed history' <<<"$PG_ERR")"
t history-token-never-printed 0 "$(grep -cF "$PG_TOKEN" <<<"$PG_ERR")"
t history-token-tree-kept "$PG_HEAD" "$(git -C "$R" rev-parse HEAD)"
t history-token-recorded 1 "$(pg_lines 'PUSH REFUSED')"
t history-token-record-never-holds-it 0 "$(grep -cF "$PG_TOKEN" "$DUTY_DIR/duty.log")"
t history-token-record-names-ref 1 "$(grep -c 'PUSH REFUSED check=check_secrets remote=fork .*refs=refs/heads/build/2-hist: token-shaped content in: conf.txt' "$DUTY_DIR/duty.log")"

# Every way to name the push runs the same hook: another remote, a bare URL,
# an alias, the git binary by its full path, a ref outside heads and tags.
git -C "$R" remote add elsewhere "$R.git"
pg_push "$R" elsewhere build/2-hist
t other-remote-refused 1 "$PG_RC"
pg_push "$R" "$R.git" build/2-hist:refs/heads/by-url
t bare-url-refused 1 "$PG_RC"
t bare-url-nothing-pushed no "$(pg_has "$R.git" by-url)"
pg_push "$R" fork build/2-hist:refs/custom/x
t custom-ref-namespace-refused 1 "$PG_RC"
git -C "$R" config alias.ship push
PG_RC=0; PG_ERR="$(cd "$R" && env "${PG_ENV[@]}" git ship fork build/2-hist 2>&1 >/dev/null)" || PG_RC=$?
t alias-refused 1 "$PG_RC"
PG_GIT="$(command -v git)"
PG_RC=0; PG_ERR="$(cd "$R" && env "${PG_ENV[@]}" "$PG_GIT" push fork build/2-hist 2>&1 >/dev/null)" || PG_RC=$?
t full-path-git-refused 1 "$PG_RC"
# A repository-local core.hooksPath (husky's, or one a session sets) does not
# take the gate away: the environment outranks every config file.
git -C "$R" config core.hooksPath "$TMP/empty-hooks"
pg_push "$R" fork build/2-hist
t local-hookspath-refused 1 "$PG_RC"
git -C "$R" config --unset core.hooksPath
# A remote-tracking ref written onto the commit hides nothing: only what the
# remote itself holds is subtracted.
git -C "$R" update-ref refs/remotes/fork/build/2-hist "$PG_HEAD"
pg_push "$R" fork build/2-hist
t spoofed-tracking-ref-refused 1 "$PG_RC"
t spoofed-tracking-ref-nothing-pushed no "$(pg_has "$R.git" build/2-hist)"
# The commit held only under a ref outside heads and tags is not "published"
# for this gate: refused still.
git -C "$R" push -q fork "$PG_HEAD:refs/hidden/x" 2>/dev/null
pg_push "$R" fork build/2-hist
t non-branch-ref-exempts-nothing 1 "$PG_RC"
# An upstream that is not owner/name exempts nothing: `../evil` would reach a
# local repository that holds the commit.
git init -q --bare "$TMP/evil.git"; git -C "$R" push -q "$TMP/evil.git" build/2-hist 2>/dev/null
git -C "$R" config crew.fork-upstream ../evil
pg_push "$R" fork build/2-hist
t dotted-upstream-exempts-nothing 1 "$PG_RC"
t dotted-upstream-refused-as-a-secret 1 "$(grep -c 'token-shaped content in: conf.txt' <<<"$PG_ERR")"
git -C "$R" config --unset crew.fork-upstream

# --- what is published beside the diff ---------------------------------------------
R="$(pg_repo names)"
git -C "$R" checkout -qb build/3-names
pg_commit "$R" ok.txt fine
pg_push "$R" fork "build/3-names:refs/heads/x-$PG_TOKEN"
t ref-name-refused 1 "$PG_RC"
t ref-name-never-printed 0 "$(grep -cF "$PG_TOKEN" <<<"$PG_ERR")"
t ref-name-redacted-in-the-record 0 "$(grep -cF "$PG_TOKEN" "$DUTY_DIR/duty.log")"
t ref-name-record-says-redacted 1 "$(grep -c 'refs=(redacted): ' "$DUTY_DIR/duty.log")"
t ref-name-advice-renames 1 "$(grep -c 'push under another name' <<<"$PG_ERR")"
t ref-name-advice-no-rewrite 0 "$(grep -c 'rewrite' <<<"$PG_ERR")"
# A real key of the sk- shape in a branch name is still one.
PG_SK="sk""-proj-$(pg_rand 20)Ab1$(pg_rand 20)"
pg_push "$R" fork "build/3-names:refs/heads/fix/$PG_SK"
t sk-key-branch-name-refused 1 "$PG_RC"
t sk-key-branch-name-is-a-secret 1 "$(grep -c 'push REFUSED by check_secrets — token-shaped ref name' <<<"$PG_ERR")"
R="$(pg_repo fname)"
git -C "$R" checkout -qb build/3-fname
pg_commit "$R" "k-$PG_TOKEN.txt" fine 'add a file'
git -C "$R" rm -q "k-$PG_TOKEN.txt"; git -C "$R" commit -qm gone
pg_push "$R" fork build/3-fname
t file-name-refused 1 "$PG_RC"
t file-name-never-printed 0 "$(grep -cF "$PG_TOKEN" <<<"$PG_ERR")"
t file-name-never-recorded 0 "$(grep -cF "$PG_TOKEN" "$DUTY_DIR/duty.log")"
# A secret-shaped path under a token-shaped directory: the hit names the
# path, so it is said redacted.
R="$(pg_repo dname)"
git -C "$R" checkout -qb build/3-dname
mkdir -p "$R/d-$PG_TOKEN"; pg_commit "$R" "d-$PG_TOKEN/.env.local" A=1 'add env'
pg_push "$R" fork build/3-dname
t path-hit-refused 1 "$PG_RC"
t path-hit-redacted 1 "$(grep -c 'blocked: (redacted: a token-shaped name)' <<<"$PG_ERR")"
t path-hit-never-printed 0 "$(grep -cF "$PG_TOKEN" <<<"$PG_ERR")"
R="$(pg_repo author)"
git -C "$R" checkout -qb build/3-author
printf 'a\n' >"$R/a"; git -C "$R" add a
git -C "$R" -c user.email="$PG_TOKEN@example.invalid" commit -qm a
pg_push "$R" fork build/3-author
t author-email-refused 1 "$PG_RC"
t author-email-named 1 "$(grep -c 'token-shaped content in: author or committer' <<<"$PG_ERR")"
R="$(pg_repo message)"
git -C "$R" checkout -qb build/3-msg
pg_commit "$R" x x "use $PG_TOKEN"
pg_push "$R" fork build/3-msg
t commit-message-refused 1 "$PG_RC"
t commit-message-named 1 "$(grep -c 'token-shaped content in: commit message' <<<"$PG_ERR")"
R="$(pg_repo tag)"
git -C "$R" tag -a v1 -m "release $PG_TOKEN"
pg_push "$R" fork v1
t tag-message-refused 1 "$PG_RC"
t tag-message-nothing-pushed "" "$(git -C "$R.git" tag)"
t tag-message-named 1 "$(grep -c 'token-shaped content in: tag ' <<<"$PG_ERR")"
# A tag of a tag: the inner one's message is published too.
git -C "$R" tag -a inner -m "inner $PG_TOKEN" main
git -C "$R" tag -a outer -m "outer, clean" inner
git -C "$R" tag -d inner >/dev/null
pg_push "$R" fork outer
t nested-tag-refused 1 "$PG_RC"
t nested-tag-nothing-pushed "" "$(git -C "$R.git" tag)"

# --- Git LFS content is outside the gate: refused, and not as a secret -------------
R="$(pg_repo lfs)"
git -C "$R" checkout -qb build/4-lfs
printf 'version https://git-lfs.github.com/spec/v1\noid sha256:%064d\nsize 12\n' 0 >"$R/big.bin"
git -C "$R" add big.bin; git -C "$R" commit -qm lfs
PG_BEFORE="$(pg_lines 'PUSH REFUSED')"
pg_push "$R" fork build/4-lfs
t lfs-pointer-refused 1 "$PG_RC"
t lfs-pointer-named 1 "$(grep -c 'lfs: a Git LFS pointer in big.bin' <<<"$PG_ERR")"
t lfs-pointer-advice 1 "$(grep -c 'uploaded by git-lfs, outside this gate' <<<"$PG_ERR")"
t lfs-pointer-not-a-secret "$PG_BEFORE" "$(pg_lines 'PUSH REFUSED')"
t lfs-pointer-blocked-line 1 "$(grep -c 'PUSH BLOCKED check=check_secrets .*lfs: a Git LFS pointer in big.bin' "$DUTY_DIR/duty.log")"

# --- a secret-shaped path, added and removed again ------------------------------
R="$(pg_repo envfile)"
git -C "$R" checkout -qb build/5-env
pg_commit "$R" .env.local A=1
git -C "$R" rm -q .env.local; git -C "$R" commit -qm 'drop env'
PG_BEFORE="$(pg_lines 'PUSH REFUSED')"
pg_push "$R" fork build/5-env
t env-file-no-token-blocked 1 "$PG_RC"
t env-file-no-token-says-so 1 "$(grep -c 'push BLOCKED by check_secrets — blocked: a file that is a secret by its name, with no token in it: .env.local' <<<"$PG_ERR")"
t env-file-no-token-advice 1 "$(grep -c 'confirm it holds none' <<<"$PG_ERR")"
t env-file-no-token-not-a-secret "$PG_BEFORE" "$(pg_lines 'PUSH REFUSED')"
R="$(pg_repo dotenv)"
git -C "$R" checkout -qb build/5-dotenv
pg_commit "$R" .env 'A=1'
pg_push "$R" fork build/5-dotenv
t dotenv-no-token-blocked 1 "$(grep -c 'push BLOCKED by check_secrets — blocked: .*: .env$' <<<"$PG_ERR")"
pg_commit "$R" .env "GH=$PG_TOKEN"
pg_push "$R" fork build/5-dotenv
t dotenv-token-refused 1 "$(grep -c 'push REFUSED by check_secrets — token-shaped content in: .env' <<<"$PG_ERR")"
t dotenv-token-recorded-as-secret 1 "$(grep -c 'PUSH REFUSED check=check_secrets .*refs=refs/heads/build/5-dotenv: token-shaped content in: .env' "$DUTY_DIR/duty.log")"
R="$(pg_repo envexample)"
git -C "$R" checkout -qb build/5-example
pg_commit "$R" .env.example A=
pg_push "$R" fork build/5-example
t env-example-goes 0 "$PG_RC"

# --- every name that is a secret by convention is asked about (#1006 r3) --------
# Each with content no token shape matches: a database password, a DER key.
R="$(pg_repo highrisk)"
for pg_n in .env.staging .env.test .envrc .env.d/app.conf .env/prod .netrc .pgpass .pypirc .git-credentials credentials.json \
  id_dsa id_ecdsa store.jks app.keystore vault.kdbx .kube/config server.key AuthKey.p8 putty.ppk cert.p12; do
  git -C "$R" checkout -q -B hr main
  mkdir -p "$R/$(dirname "$pg_n")"
  pg_commit "$R" "$pg_n" 'machine db.internal login app password hunter2' "add $pg_n"
  pg_push "$R" fork hr
  t "high-risk-blocked:$pg_n" "1 no" "$(grep -c "push BLOCKED by check_secrets — blocked: a file that is a secret by its name, with no token in it: ${pg_n//./\\.}\$" <<<"$PG_ERR") $(pg_has "$R.git" hr)"
done
for pg_n in .env.sample .env.template; do
  git -C "$R" checkout -q -B ok-$pg_n main
  pg_commit "$R" "$pg_n" 'A=' "add $pg_n"
  pg_push "$R" fork "ok-$pg_n"
  t "high-risk-template-goes:$pg_n" 0 "$PG_RC"
done
# A name git would quote for a terminal is read as stored: `"`, a newline.
git -C "$R" checkout -q -B quoted main
mkdir -p "$R/q\"d"; pg_commit "$R" "q\"d/.env" 'A=1' 'quoted dir'
pg_push "$R" fork quoted
t high-risk-quoted-dir-blocked 1 "$(grep -c 'blocked: .*: q"d/\.env$' <<<"$PG_ERR")"
git -C "$R" checkout -q -B newline main
pg_commit "$R" $'nl\nserver.key' 'k' 'newline name'
pg_push "$R" fork newline
t high-risk-newline-name-blocked 1 "$(grep -c 'blocked: .*: nl\\nserver\.key$' <<<"$PG_ERR")"
t high-risk-newline-name-not-pushed no "$(pg_has "$R.git" newline)"
# The record names a harmless ref as itself: the gate's own name rule.
git -C "$R" checkout -q -B fix/sk-learn-compatibility-pin main
pg_commit "$R" .env.staging 'A=1'
pg_push "$R" fork fix/sk-learn-compatibility-pin
t sk-like-ref-shown-in-the-record 1 "$(grep -c 'PUSH BLOCKED check=check_secrets .*refs=refs/heads/fix/sk-learn-compatibility-pin: blocked' "$DUTY_DIR/duty.log")"
t high-risk-blocked-names-the-allow-key 1 "$(grep -c "fleet.conf's PUSH_GATE_ALLOW_NAMES" <<<"$PG_ERR")"

# --- the operator's allow list lifts a NAME block, never a content one (#1006 r4) ---
mkdir -p "$DUTY_DIR/conf"
printf '%s\n' "PUSH_GATE_ALLOW_NAMES='locales/*.key, .env.development'" >"$DUTY_DIR/conf/fleet.conf"
git -C "$R" checkout -q -B allow main
mkdir -p "$R/locales"; pg_commit "$R" locales/en.key 'greeting=hello'
pg_commit "$R" .env.development 'API_URL=http://localhost'
pg_push "$R" fork allow
t allow-list-lifts-the-name-block 0 "$PG_RC"
git -C "$R" checkout -q -B allow-not-listed main
pg_commit "$R" deck.key 'slides'
pg_push "$R" fork allow-not-listed
t allow-list-only-what-it-names 1 "$(grep -c 'blocked: .*: deck\.key$' <<<"$PG_ERR")"
git -C "$R" checkout -q -B allow-content main
pg_commit "$R" .env.development "GH=$PG_TOKEN"
pg_push "$R" fork allow-content
t allow-list-content-still-read 1 "$(grep -c 'push REFUSED by check_secrets — token-shaped content in: .env.development' <<<"$PG_ERR")"
# Case is ignored, as the name check ignores it (#1006 r5).
git -C "$R" checkout -q -B allow-case main
mkdir -p "$R/Locales"; pg_commit "$R" Locales/FR.KEY 'greeting=bonjour'
pg_push "$R" fork allow-case
t allow-list-ignores-case 0 "$PG_RC"
# A glob that matches every path makes the whole list ignored, and said.
printf '%s\n' "PUSH_GATE_ALLOW_NAMES='.env.development, **'" >"$DUTY_DIR/conf/fleet.conf"
git -C "$R" checkout -q -B allow-all main
pg_commit "$R" .env.development 'API_URL=http://localhost'
pg_push "$R" fork allow-all
t allow-list-match-all-ignored 1 "$(grep -c 'blocked: .*: \.env\.development$' <<<"$PG_ERR")"
t allow-list-match-all-said 1 "$(grep -c 'PUSH_GATE_ALLOW_NAMES in fleet.conf has a glob that matches every path' <<<"$PG_ERR")"
# However the match-everything glob is spelled (#1006 r6).
for pg_g in '?*' '*?' '[!x]*' '*[!/]' '+(*)' '@(*|x)' '**/.*' '*/.*'; do
  printf '%s\n' "PUSH_GATE_ALLOW_NAMES='.env.development, $pg_g'" >"$DUTY_DIR/conf/fleet.conf"
  pg_push "$R" fork allow-all
  t "allow-list-match-all-spelled:$pg_g" "1 1" "$(grep -c 'blocked: .*: \.env\.development$' <<<"$PG_ERR") $(grep -c 'has a glob that matches every path' <<<"$PG_ERR")"
done
rm -f "$DUTY_DIR/conf/fleet.conf"
git -C "$R" checkout -q -B allow-env main
pg_commit "$R" .env.development 'API_URL=http://localhost'
PG_RC=0
PG_ERR="$(cd "$R" && PUSH_GATE_ALLOW_NAMES='*' env "${PG_ENV[@]}" git push fork allow-env 2>&1 >/dev/null)" || PG_RC=$?
t allow-list-never-from-the-session-env 1 "$(grep -c 'blocked: .*: \.env\.development$' <<<"$PG_ERR")"

# --- a keyed secret in a ref name is refused, and redacted (#1006 r4) ---------------
git -C "$R" checkout -q -B keyed main
pg_commit "$R" k.txt 'plain'
pg_push "$R" fork 'HEAD:refs/heads/x/_password=Hunter2xyzQ'
t keyed-ref-name-refused 1 "$(grep -c 'push REFUSED by check_secrets — token-shaped ref name' <<<"$PG_ERR")"
t keyed-ref-name-redacted 0 "$(grep -c 'Hunter2xyzQ' "$DUTY_DIR/duty.log")"
# A keyed shape in a name needs a value that looks like a secret (#1006 r5).
for pg_n in 'fix/user_password=reset-flow' 'data/user_password=redacted'; do
  pg_push "$R" fork "HEAD:refs/heads/$pg_n"
  t "keyed-ref-name-words-go:$pg_n" "0 yes" "$PG_RC $(pg_has "$R.git" "$pg_n")"
done
# A machine-shaped value counts in one case only too (#1006 r6): an npm
# UUID, a 40-character lower-case AWS secret.
pg_hex="$(od -An -tx1 -N16 /dev/urandom | tr -d ' \n')"
pg_uuid="${pg_hex:0:8}-${pg_hex:8:4}-${pg_hex:12:4}-${pg_hex:16:4}-${pg_hex:20:12}"
pg_aws="$(pg_rand 36 | tr '[:upper:]' '[:lower:]')7k3q"
for pg_n in "npm/_authToken=$pg_uuid" "aws/aws_secret_access_key=$pg_aws"; do
  pg_push "$R" fork "HEAD:refs/heads/$pg_n"
  t "keyed-ref-name-machine-refused:${pg_n%%/*}" "1 no" "$(grep -c 'push REFUSED by check_secrets — token-shaped ref name' <<<"$PG_ERR") $(pg_has "$R.git" "$pg_n")"
done
t keyed-ref-name-machine-redacted 0 "$(grep -cF -e "$pg_uuid" -e "$pg_aws" "$DUTY_DIR/duty.log")"
# Judged a `/` segment at a time, the shape found anywhere in one (#1006 r7):
# words joined by slashes go; a suffix does not hide a secret.
pg_n='x/_password=reset/flow/for/users/v2/pages/home1'
pg_push "$R" fork "HEAD:refs/heads/$pg_n"
t keyed-ref-name-slashed-words-go "0 yes" "$PG_RC $(pg_has "$R.git" "$pg_n")"
for pg_n in "s1/_authToken=$pg_uuid/x" "s2/_authToken=$pg_uuid.json" "s3/aws_secret_access_key=$pg_aws-wip"; do
  pg_push "$R" fork "HEAD:refs/heads/$pg_n"
  t "keyed-ref-name-suffixed-refused:${pg_n%%/*}" "1 no" "$(grep -c 'push REFUSED by check_secrets — token-shaped ref name' <<<"$PG_ERR") $(pg_has "$R.git" "$pg_n")"
done
# A ref name cannot hold `:`; a file name can.
git -C "$R" checkout -q -B keyed-file main
mkdir -p "$R/docs"; pg_commit "$R" 'docs/_auth:loginFlowWorks.md' 'how login works' 'add a doc'
pg_push "$R" fork keyed-file
t keyed-file-name-words-go 0 "$PG_RC"
git -C "$R" checkout -q -B keyed-file-real main
mkdir -p "$R/docs"; pg_commit "$R" 'docs/_auth:Hunter2xyzQ.md' 'x' 'add a doc'
pg_push "$R" fork keyed-file-real
t keyed-file-name-secret-refused 1 "$(grep -c 'push REFUSED by check_secrets — token-shaped file name' <<<"$PG_ERR")"

# --- a session's own log and diff config changes nothing the gate reads (#1006 r4) --
R="$(pg_repo pinned)"
git -C "$R" config log.showRoot false
git -C "$R" checkout -q --orphan rooted
git -C "$R" rm -rq --cached . ; rm -f "$R/README.md"
pg_commit "$R" root.txt "k=$PG_TOKEN" 'a root commit'
pg_push "$R" fork rooted
t show-root-off-still-read 1 "$(grep -c 'push REFUSED by check_secrets — token-shaped content in: root.txt' <<<"$PG_ERR")"
# A replace ref shows git log a clean commit; a push sends the real one.
git -C "$R" checkout -q -B replaced main
pg_commit "$R" leak.txt "k=$PG_TOKEN" 'the real commit'
pg_real="$(git -C "$R" rev-parse HEAD)"
git -C "$R" checkout -q -B decoy main; pg_commit "$R" leak.txt 'clean' 'the decoy'
git -C "$R" replace "$pg_real" "$(git -C "$R" rev-parse HEAD)"
git -C "$R" checkout -q replaced
pg_push "$R" fork replaced
t replace-ref-not-seen-through 1 "$(grep -c 'push REFUSED by check_secrets — token-shaped content in: leak.txt' <<<"$PG_ERR")"
t replace-ref-not-pushed no "$(pg_has "$R.git" replaced)"
git -C "$R" replace -d "$pg_real"

# --- a grafts file is blocked as unknown (#1006 r5) ----------------------------------
# The graft makes g's parent the secret commit; a scan that ignored grafts
# would read none of it, and the push walks it.
R="$(pg_repo grafted)"
git -C "$R" checkout -q -B sec main; pg_commit "$R" s.txt "k=$PG_TOKEN"; pg_sec="$(git -C "$R" rev-parse HEAD)"
git -C "$R" checkout -q -B g main; pg_commit "$R" g g; git -C "$R" branch -qD sec
printf '%s %s %s\n' "$(git -C "$R" rev-parse HEAD)" "$(git -C "$R" rev-parse main)" "$pg_sec" >"$R/.git/info/grafts"
pg_push "$R" fork g
t grafts-blocked 1 "$(grep -c 'push BLOCKED by check_secrets — unknown: this repository has a grafts file' <<<"$PG_ERR")"
t grafts-not-pushed no "$(pg_has "$R.git" g)"
rm -f "$R/.git/info/grafts"

# --- commits are read as git stores them (#1006 r5) --------------------------------
R="$(pg_repo rawcommit)"
pg_tree="$(git -C "$R" rev-parse 'main^{tree}')"; pg_par="$(git -C "$R" rev-parse main)"
pg_raw() { # HEADERS MESSAGE — a commit on main, as given
  printf 'tree %s\nparent %s\nauthor a <a@example.invalid> 1700000000 +0000\ncommitter a <a@example.invalid> 1700000000 +0000\n%s\n%s\n' \
    "$pg_tree" "$pg_par" "$1" "$2" | git -C "$R" hash-object -t commit -w --stdin
}
git -C "$R" update-ref refs/heads/enc "$(pg_raw 'encoding IBM037
' 'plain message')"
pg_push "$R" fork enc
t encoding-not-utf8-blocked 1 "$(grep -c 'push BLOCKED by check_secrets — encoding: commit .* declares its message in IBM037, not UTF-8' <<<"$PG_ERR")"
t encoding-not-utf8-advice 1 "$(grep -c 'recommit it in UTF-8' <<<"$PG_ERR")"
t encoding-not-utf8-not-pushed no "$(pg_has "$R.git" enc)"
git -C "$R" update-ref refs/heads/enc8 "$(pg_raw 'encoding UTF-8
' 'plain message')"
pg_push "$R" fork enc8
t encoding-utf8-goes 0 "$PG_RC"
# Read in one batch, every commit is read whole, not only the first: an
# encoded commit under a plain one is still found.
pg_par="$(git -C "$R" rev-parse refs/heads/enc)"
git -C "$R" update-ref refs/heads/enc-deep "$(pg_raw '' 'a plain child')"
pg_push "$R" fork enc-deep
t encoding-below-a-plain-commit-blocked 1 "$(grep -c 'encoding: commit .* declares its message in IBM037' <<<"$PG_ERR")"
pg_par="$(git -C "$R" rev-parse main)"
git -C "$R" update-ref refs/heads/xhdr "$(pg_raw "x-note $PG_TOKEN
" 'plain message')"
pg_push "$R" fork xhdr
t extra-header-token-refused 1 "$(grep -c 'push REFUSED by check_secrets — token-shaped content in: commit header' <<<"$PG_ERR")"
# The encoding a session's own config writes is caught the same way.
git -C "$R" checkout -q -B cfgenc main
git -C "$R" -c i18n.commitEncoding=ISO-8859-1 commit -q --allow-empty -m 'plain'
pg_push "$R" fork cfgenc
t encoding-from-config-blocked 1 "$(grep -c 'encoding: commit .* declares its message in ISO-8859-1' <<<"$PG_ERR")"

# --- merging main in re-flags nothing main already has (#1006 r5) -------------------
R="$(pg_repo mergemain)"
git -C "$R" checkout -q -b feat main; pg_commit "$R" f f
git -C "$R" push -q fork feat 2>/dev/null
git -C "$R" checkout -q main
printf 'version https://git-lfs.github.com/spec/v1\noid sha256:%064d\nsize 12\n' 0 >"$R/big.bin"
printf 'A=1\n' >"$R/.env"
git -C "$R" add -f big.bin .env; git -C "$R" commit -qm 'lfs and env, on main'
git -C "$R" push -q fork main 2>/dev/null
git -C "$R" checkout -q feat; git -C "$R" merge -q --no-edit main
pg_push "$R" fork feat
t merge-from-main-goes 0 "$PG_RC"
# A pointer the merge itself adds, in no parent, is still read.
git -C "$R" checkout -q -B evil-lfs feat~1; pg_commit "$R" e e
git -C "$R" merge -q --no-commit main 2>/dev/null
printf 'version https://git-lfs.github.com/spec/v1\noid sha256:%064d\nsize 13\n' 1 >"$R/new.bin"
git -C "$R" add new.bin; git -C "$R" commit -qm 'merge main'
pg_push "$R" fork evil-lfs
t evil-merge-lfs-blocked 1 "$(grep -c 'lfs: a Git LFS pointer in new.bin' <<<"$PG_ERR")"
t evil-merge-lfs-only-its-own 0 "$(grep -c 'lfs: a Git LFS pointer in big.bin' <<<"$PG_ERR")"

# --- a commit read that fails part-way fails the push (#1006 r7) -------------------
R="$(pg_repo batch)"
git -C "$R" checkout -q -b b1; pg_commit "$R" a.txt a; pg_commit "$R" b.txt b
pg_head="$(git -C "$R" rev-parse HEAD)"
pg_fake_batch() { # a cat-file --batch that dies part-way
  printf '%s commit 400\ntree %s\n' "$pg_head" "$pg_head"; return 1
}
git -C "$R" rev-list main..b1 | _wt_tag_commits git -C "$R" >/dev/null; rc=$?
t batch-whole-reads 0 "$rc"
printf '%s\n' "$pg_head" | _wt_tag_commits pg_fake_batch >/dev/null; rc=$?
t batch-dying-part-way-fails 3 "$rc"
printf '%s\n' "$pg_head" "$(printf '%040d' 7)" | _wt_tag_commits git -C "$R" >/dev/null; rc=$?
t batch-missing-object-fails 3 "$rc"
# Through the gate: a git whose --batch dies, as a real one could.
mkdir -p "$TMP/shim"
PG_REAL_GIT="$(command -v git)"; export PG_REAL_GIT
cat >"$TMP/shim/git" <<'SHIM'
#!/bin/sh
for a in "$@"; do
  if [ "$a" = --batch ]; then "$PG_REAL_GIT" "$@" | head -c 60; exit 1; fi
done
exec "$PG_REAL_GIT" "$@"
SHIM
chmod +x "$TMP/shim/git"
PG_HITS="$(printf 'refs/heads/b1 %s refs/heads/b1 %040d\n' "$pg_head" 0 | PATH="$TMP/shim:$PATH" _wt_push_gate_hits "$R" "$R.git")"
t batch-dying-gate-unknown 1 "$(grep -c '^unknown: git could not read every commit this push sends' <<<"$PG_HITS")"
t batch-dying-scan-unscanned 1 "$(grep -c '^unscanned: git could not read every commit' <<<"$PG_HITS")"

# --- a tag that names a blob or a tree is read too (#1006 r6) ---------------------
R="$(pg_repo tagobj)"
pg_tag_has() { git -C "$1" rev-parse -q --verify "refs/tags/$2" >/dev/null && echo yes || echo no; }
pg_blob="$(printf 'k=%s\n' "$PG_TOKEN" | git -C "$R" hash-object -w --stdin)"
pg_clean="$(printf 'plain\n' | git -C "$R" hash-object -w --stdin)"
pg_tree="$(printf '100644 blob %s\tsecret.txt\n' "$pg_blob" | git -C "$R" mktree)"
git -C "$R" tag -a -m ok tb-annotated "$pg_blob"
git -C "$R" tag tb-light "$pg_blob"
git -C "$R" tag -a -m ok tt-annotated "$pg_tree"
git -C "$R" tag tt-light "$pg_tree"
for pg_n in tb-annotated tb-light tt-annotated tt-light; do
  pg_push "$R" fork "refs/tags/$pg_n:refs/tags/$pg_n"
  t "tag-to-object-refused:$pg_n" "1 no" "$(grep -c 'push REFUSED by check_secrets — token-shaped content in: tagged object' <<<"$PG_ERR") $(pg_tag_has "$R.git" "$pg_n")"
done
git -C "$R" tag tb-clean "$pg_clean"
pg_push "$R" fork refs/tags/tb-clean:refs/tags/tb-clean
t tag-to-clean-blob-goes "0 yes" "$PG_RC $(pg_tag_has "$R.git" tb-clean)"
# A tree's own names are read: a token-shaped one, a high-risk one.
pg_new="$(printf 'A=1\n' | git -C "$R" hash-object -w --stdin)"
pg_tree2="$(printf '100644 blob %s\t%s.txt\n100644 blob %s\t.env\n' "$pg_clean" "$PG_TOKEN" "$pg_new" | git -C "$R" mktree)"
git -C "$R" tag tt-names "$pg_tree2"
pg_push "$R" fork refs/tags/tt-names:refs/tags/tt-names
t tag-to-tree-name-refused 1 "$(grep -c 'token-shaped file name' <<<"$PG_ERR")"
t tag-to-tree-high-risk-named 1 "$(grep -c 'blocked: [^;]*: \.env\(;\|$\)' <<<"$PG_ERR")"
t tag-to-tree-name-not-pushed no "$(pg_tag_has "$R.git" tt-names)"
# What the remote already holds is not read again (#1006 r7): a tag to a
# blob it has, a tree it has, a new tree reusing its `.env` blob.
R="$(pg_repo tagpub)"
git -C "$R" checkout -q -B pub main
pg_commit "$R" leaked.txt "k=$PG_TOKEN"; pg_commit "$R" .env 'A=1'
git -C "$R" push -q fork pub 2>/dev/null
git -C "$R" tag tp-blob "$(git -C "$R" rev-parse pub:leaked.txt)"
git -C "$R" tag tp-tree "$(git -C "$R" rev-parse 'pub^{tree}')"
pg_fresh="$(printf 'fresh\n' | git -C "$R" hash-object -w --stdin)"
git -C "$R" tag tp-newtree "$(printf '100644 blob %s\t.env\n100644 blob %s\tn.txt\n' "$(git -C "$R" rev-parse pub:.env)" "$pg_fresh" | git -C "$R" mktree)"
for pg_n in tp-blob tp-tree tp-newtree; do
  pg_push "$R" fork "refs/tags/$pg_n:refs/tags/$pg_n"
  t "tag-to-public-object-goes:$pg_n" "0 yes" "$PG_RC $(pg_tag_has "$R.git" "$pg_n")"
done

# --- an evil merge's own file names are read (#1006 r4) ---------------------------
R="$(pg_repo evilmerge)"
git -C "$R" checkout -q -B side main; pg_commit "$R" s.txt s
git -C "$R" checkout -q -B evil main; pg_commit "$R" m.txt m
git -C "$R" merge -q --no-commit side 2>/dev/null
printf 'clean\n' >"$R/$PG_TOKEN.txt"; git -C "$R" add -- "$PG_TOKEN.txt"
git -C "$R" commit -qm 'merge side'
t evil-merge-is-a-merge 2 "$(git -C "$R" rev-list --parents -1 HEAD | wc -w | awk '{print $1 - 1}')"
pg_push "$R" fork evil
t evil-merge-file-name-refused 1 "$(grep -c 'push REFUSED by check_secrets — token-shaped file name' <<<"$PG_ERR")"
t evil-merge-not-pushed no "$(pg_has "$R.git" evil)"

# --- a token in a binary is read under a UTF-8 locale (#1006 r3) ------------------
# Random bytes around the token: bash's `read` under UTF-8 used to drop a
# line ending in an incomplete multibyte sequence, about every other one.
pg_miss=0
for pg_i in $(seq 1 20); do
  { printf 'bin%d\n\t' "$pg_i"; head -c 300 /dev/urandom | tr -d '\n\t\0'; printf ' %s ' "$PG_TOKEN"
    head -c 300 /dev/urandom | tr -d '\n\t\0'; printf '\n'; } >"$TMP/tagged-bin"
  [ "$(unset LC_ALL; export LANG=C.UTF-8; _wt_scan_tagged "$TMP/tagged-bin")" = "bin$pg_i" ] || pg_miss=$((pg_miss + 1))
done
t binary-token-utf8-no-misses 0 "$pg_miss"
printf 'last\n\tk=%s' "$PG_TOKEN" >"$TMP/tagged-last"
t scan-reads-a-last-line-without-newline last "$(_wt_scan_tagged "$TMP/tagged-last")"
# A tag is written once a block (#1024 PR 2 r4, H1): each line under it is
# its, and a line that is only a tag is never read as content.
printf 'a.txt\n\tclean\n\tk=%s\n\tj=%s\nb.txt\n\tclean\nk=%s\n\tclean\nc.txt\n\tv=%s\n' \
  "$PG_TOKEN" "$PG_TOKEN" "$PG_TOKEN" "$PG_TOKEN" >"$TMP/tagged-blocks"
t scan-tags-a-block-once "a.txt c.txt" "$(_wt_scan_tagged "$TMP/tagged-blocks" | paste -sd' ')"
# The shortest shape (14 bytes) is still read: WT_SCAN_MIN_LINE drops only
# lines too short to hold one, and the tag is never written for them.
R="$(pg_repo shortline)"
git -C "$R" checkout -qb build/7-short
printf '_auth=Ab3dEf7h\n' >"$R/s.cfg"; head -c 200000 /dev/zero | tr '\0' '\n' >"$R/empty.txt"
git -C "$R" add s.cfg empty.txt; git -C "$R" commit -qm short
pg_hits="$(git -C "$R" rev-parse HEAD >"$TMP/short.revs"; _wt_secret_hits "$R" "revs:$TMP/short.revs")"
t shortest-shape-still-read 1 "$(grep -c 'token-shaped content in: s.cfg' <<<"$pg_hits")"
t scan-min-line-under-shortest-shape yes "$([ "$WT_SCAN_MIN_LINE" -lt 14 ] && echo yes || echo no)"
# A key at the very start of a line, or of a file (#1024 PR 2 r5, M1): the
# prefilter's `^<tab>` took the one character `(^|[^…])sk-` could start on.
# A file that is only the key, a key starting a later line, an Anthropic
# key at the end of a file with no newline, and one after a CRLF line.
PG_SK="sk-""proj-$(pg_rand 40)"
PG_ANT="sk-""ant-api03-$(pg_rand 48)"
# Keys as long as real ones, of every character a real one holds (#1070):
# what WT_SK_GLUED reads glued to a word.
pg_b64u() { head -c 2000 /dev/urandom | tr -dc 'A-Za-z0-9_-' | head -c "$1"; }
PG_SK_LONG="sk-""proj-$(pg_b64u 156)"
PG_ANT_LONG="sk-""ant-api03-$(pg_b64u 93)AA"
PG_OR="sk-""or-v1-$(head -c 400 /dev/urandom | od -An -tx1 | tr -dc 0-9a-f | head -c 64)"
# Keys only WT_SK_ESCAPED reads (#1070 r2, C9): a 32-hex one, and a
# 22-character url-safe one with a capital.
PG_HEX32="sk-""$(head -c 400 /dev/urandom | od -An -tx1 | tr -dc 0-9a-f | head -c 32)"
PG_L22="sk-""Q$(pg_b64u 21)"
printf 'only\n\t%s\nstart\n\tclean line here\n\t%s and more\neof\n\tx\n\t%s' "$PG_SK" "$PG_SK" "$PG_ANT" >"$TMP/tagged-sk"
t scan-key-at-line-start "eof only start" "$(_wt_scan_tagged "$TMP/tagged-sk" | paste -sd' ')"
R="$(pg_repo skstart)"
pg_sk_n=0
for pg_case in only start noeol crlf json pct ansi esc csi; do
  git -C "$R" checkout -q -B "build/12-$pg_case" main
  case "$pg_case" in
    only) printf '%s\n' "$PG_SK" >"$R/key.txt" ;;
    start) printf 'notes for the build\n%s is the key\n' "$PG_SK" >"$R/key.txt" ;;
    noeol) printf 'notes\n%s' "$PG_ANT" >"$R/key.txt" ;;
    crlf) printf 'notes\r\n%s\r\nmore\r\n' "$PG_ANT" >"$R/key.txt" ;;
    # Glued to a word character (#1070): an escaped newline in a JSON
    # string, a URL-encoded quote, an ANSI colour code (r1, M2: OpenRouter's
    # key).
    json) printf '{"env": "A=1\\n%s"}\n' "$PG_SK_LONG" >"$R/key.txt" ;;
    pct) printf 'curl "https://x.invalid/?q=%%22%s%%22"\n' "$PG_ANT_LONG" >"$R/key.txt" ;;
    ansi) printf '\033[32m%s\033[0m\n' "$PG_OR" >"$R/key.txt" ;;
    # Only after the escape (r2, C9): an escaped newline, and grep's colour
    # with its erase-line (r2, C4).
    esc) printf '{"env": "A=1\\n%s"}\n' "$PG_HEX32" >"$R/key.txt" ;;
    csi) printf '\033[01;31m\033[K%s\033[m\033[K\n' "$PG_L22" >"$R/key.txt" ;;
  esac
  git -C "$R" add key.txt; git -C "$R" commit -qm "$pg_case"
  pg_push "$R" fork "build/12-$pg_case"
  [ "$(grep -c 'push REFUSED by check_secrets — token-shaped content in: key.txt' <<<"$PG_ERR") $(pg_has "$R.git" "build/12-$pg_case")" = "1 no" ] \
    && pg_sk_n=$((pg_sk_n + 1))
done
t push-key-at-line-start-refused 9 "$pg_sk_n"
# Every shape, at the start of a line: none is anchored on what precedes it
# but `sk-`, and the prefilter now reads that one bare.
pg_miss=""
for pg_s in "$PG_TOKEN" "github_pat_$(pg_rand 40)" "npm_$(pg_rand 36)" "$PG_SK" "sk_live_$(pg_rand 24)" \
  "xoxb-$(pg_rand 20)" "AKIA$(pg_rand 16 | tr '[:lower:]' '[:upper:]')" "AIza$(pg_rand 35)" "glpat-$(pg_rand 20)" \
  "hooks.slack.com/services/$(pg_rand 30)" "-----BEGIN RSA PRIVATE KEY-----" "_auth=Ab3dEf7h9" \
  "aws_secret=$(pg_rand 40)" "\"auth\": \"$(pg_rand 24)\""; do
  printf 'f\n\t%s\n' "$pg_s" >"$TMP/tagged-one"
  [ "$(_wt_scan_tagged "$TMP/tagged-one")" = f ] || pg_miss="$pg_miss ${pg_s:0:6}"
done
t scan-every-shape-at-line-start "" "$pg_miss"
# WT_SK_ANCHORED keeps its anchor in the scan's grep, the tab standing for
# the character before it (r6, L1): honest `task-…`, `disk-…`, `mask-…`
# lines match no shape and never reach the weigher, and 20,000 of them push well
# within a small push's deadline on the host (120 s); a key mid-line, quoted
# or at the start still hits. A key glued to a word, `task-<key>`, is read
# by WT_SK_GLUED (#1070); a kebab id is not.
{ printf 'k\n'; printf '\t%s\n' "$PG_SK" "x $PG_ANT" "\"$PG_SK\"" "task-list-item-container-variant-with-a-long-kebab-id-42" \
  "f($PG_SK)" "task-${PG_SK_LONG#sk-}"; } >"$TMP/tagged-skpre"
t scan-sk-prefilter-anchored "1 5" "$(_wt_scan_tagged "$TMP/tagged-skpre" | wc -l) $(LC_ALL=C grep -caE -- "$WT_TOKEN_RE" "$TMP/tagged-skpre")"
# A key glued to what precedes it (#1070): every kind a real key names,
# OpenRouter's, and the bare 48-character body, each after every character
# it can hide behind (a word character, an escape, a URL-encoded or an
# HTML-escaped quote, an ANSI colour code, punctuation, the line's start),
# one block each, one scan. `proj-a_Q…` has a `_` before its capital.
PG_SK_KEYS=("sk-""$(pg_rand 20)T3BlbkFJ$(pg_rand 20)" "sk-""$(pg_rand 48)" "sk-""$(head -c 2000 /dev/urandom | tr -dc 'A-Za-z' | head -c 48)" \
  "sk-""$(pg_rand 40)" "sk-""$(pg_rand 64)" "sk-""or-v1-$(head -c 400 /dev/urandom | od -An -tx1 | tr -dc 0-9a-f | head -c 64)" \
  "sk-""proj-a_Q$(pg_rand 39)")
for pg_k in proj svcacct admin None ant-api03 ant-admin01 ant-oat01 ant-ort01; do
  PG_SK_KEYS+=("sk-""$pg_k-$(pg_b64u 93)AA" "sk-""$pg_k-Q$(pg_rand 39)")
done
PG_SK_AT=('' a z A Z 0 9 _ - KEY x_ 1 '\n' '\t' '\r' "\\\\" '\"' '%22' '%27' '%3D' '%20' '\u0022' '\x22' '&quot;' '&#34;' \
  '"' "'" '`' '=' ':' '/' ' ' $'\t' '(' '[' '{' '<' ',' ';' '|' '+' '.' '@' '#' '\u001b[32m' $'\e[0m' '\033[1;31m')
pg_n=0
for pg_k in "${PG_SK_KEYS[@]}"; do
  for pg_at in "${PG_SK_AT[@]}"; do
    pg_n=$((pg_n + 1)); printf 'g%d\n' "$pg_n"
    if [ -z "$pg_at" ]; then printf '\t%s\n' "$pg_k"; else printf '\t{"k": "v%s%s"}\n' "$pg_at" "$pg_k"; fi
  done
done >"$TMP/tagged-glued"
t scan-sk-glued-cases "23 47" "${#PG_SK_KEYS[@]} ${#PG_SK_AT[@]}"
t scan-sk-glued-every-place "$pg_n" "$(_wt_scan_tagged "$TMP/tagged-glued" | wc -l)"
# The `sk-` keys of other providers (#1070 r1, M2), short or hex (a 32-hex
# DeepSeek-style key, a 22-character LiteLLM-style one), are caught after
# an escape or an encoding as after a space (WT_SK_ESCAPED), 20 characters
# on; glued to an identifier or a digit they are left out on purpose (a
# `task-<md5>` name), as after an ANSI code past 31 characters.
pg_hex32="$(head -c 400 /dev/urandom | od -An -tx1 | tr -dc 0-9a-f | head -c 32)"
pg_n=0
for pg_k in "sk-$pg_hex32" "sk-""Ab$(pg_b64u 18)"; do
  # r2 (C4, C5): grep's and gcc's colour, `ESC[K` after it, an erase-line,
  # a colon SGR; double URL encoding, a URL-encoded backslash, quoted-
  # printable, octal, `\0 \f \b \v`, Python's `\U`.
  for pg_at in '\n' '\t' '\r' '%22' '%3D' '\u000a' '\x22' '\u001b[32m' $'\e[0m' '\033[38;5;208m' ' ' '"' \
    $'\e[01;31m\e[K' $'\e[2K' $'\e[38:5:208m' '\033[K' '%2522' '%5Cn' '%5Cu0022' '=3D' '=22' '\012' '\042' '\0' '\f' '\b' '\v' \
    '\U0000000A'; do
    pg_n=$((pg_n + 1)); printf 'e%d\n\t{"k": "v%s%s"}\n' "$pg_n" "$pg_at" "$pg_k"
  done
  for pg_at in KEY x_ 1 "[$(printf '0;%.0s' $(seq 16))m"; do printf 'gap\n\t{"k": "v%s%s"}\n' "$pg_at" "$pg_k"; done
done >"$TMP/tagged-escaped"
t scan-sk-escaped-other-providers "56 0" "$(_wt_scan_tagged "$TMP/tagged-escaped" | grep -c '^e') $(_wt_scan_tagged "$TMP/tagged-escaped" | grep -c '^gap')"
# After an escape, a body whose first 20 are lower-case kebab is a name
# (r2, C8): a Windows path's `\tsk-…`, `\nsk-…`, `\bsk-…` component, a
# `sk-learn-…` id after an escape. The rule's edges: 20 with no `-` is a
# key, 19 then a `-` is not; a capital at offset 19 is, at 20 not; and
# the floor, 20.
pg_lc() { head -c 4000 /dev/urandom | tr -dc '[:lower:]' | head -c "$1"; }
for pg_c in 'w1 C:\work\tsk-forensics-toolkit-build\out.txt' 'w2 C:\Users\nsk-deployment-runner-2024\log.txt' \
  'w3 C:\Users\bsk-admin-tools-for-windows-x\y' 'w4 {"a": "x\nsk-learn-compatibility-pin-extra"}' \
  'w5 %2Fsk-learn-compatibility-pin-extra' $'w6 \e[32msk-learn-compatibility-pin-extra' \
  "k19 \\nsk-$(pg_lc 19)-$(pg_lc 10)" "c20 \\nsk-$(pg_lc 19)-Q$(pg_lc 5)" "f19 \\nsk-Q$(pg_lc 18)" \
  "d20 \\nsk-$(pg_lc 20)" "c19 \\nsk-$(pg_lc 9)-$(pg_lc 9)Q-$(pg_lc 3)" "c0 \\nsk-Q$(pg_lc 9)-$(pg_lc 9)" \
  "ka \\nsk-ant-api03-$(pg_lc 30)-$(pg_lc 40)_$(pg_lc 20)" "kp %22sk-proj-$(pg_lc 20)-$(pg_lc 20)-$(pg_lc 40)" \
  "kl \\tsk-proj-$(pg_lc 60)-$(pg_lc 24)" "kn \\nsk-proj-setup-scripts-for-the-windows-build-agents" \
  "kr \\bsk-admin-$(pg_lc 8)-$(pg_lc 9)-$(pg_lc 7)-$(pg_lc 12)-$(pg_lc 10)-$(pg_lc 19)"; do
  printf '%s\n\t%s\n' "${pg_c%% *}" "${pg_c#* }"
done >"$TMP/tagged-esckebab"
# A kind after an escape (r3, the C8 regression): its own `proj-` is
# kebab, and a run of 20 with no `-` in its body's first 64 makes it a
# key (ka, kp, kl); a name of words (kn, kr) has none.
t scan-sk-escaped-kebab-is-a-name "c0 c19 d20 ka kl kp" "$(_wt_scan_tagged "$TMP/tagged-esckebab" | paste -sd' ')"
# The kind rule is its own grep (r4, N2): in one regex with the rest, the
# matcher that bounds each match held 537 MiB for 1,900 real-shape kind
# keys after escapes, 3.7 GiB for 20,000. 2,000 of them, each its own file,
# are all refused, in 256 MiB of address space and well inside a minute.
python3 - "$TMP/tagged-kindmem" <<'PY'
import random, sys
r = random.Random(7)
B = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"
ctx = ["\\n", "\\t", "%22", "\\x22", "\\u001b[32m", "\x1b[0m", "%3D", "\\r"]
with open(sys.argv[1], "w") as f:
    for i in range(2000):
        k = r.choice(["sk-proj-" + "".join(r.choice(B) for _ in range(156)),
                      "sk-ant-api03-" + "".join(r.choice(B) for _ in range(93)) + "AA",
                      "sk-svcacct-" + "".join(r.choice(B) for _ in range(156))])
        f.write("k%d\n\t%s%s\n" % (i, ctx[i % len(ctx)], k))
PY
pg_t0=$SECONDS
pg_out="$( (ulimit -v 262144 && _wt_scan_tagged "$TMP/tagged-kindmem" | wc -l; echo "rc${PIPESTATUS[0]}") 2>&1 | paste -sd' ')"
t scan-kind-keys-bounded "2000 rc0 1" "$pg_out $((SECONDS - pg_t0 < 60))"

# The scan fails closed (r2, C1): a reader that dies, a grep that runs out
# of memory (exit 2), the merge, the stage after it, a reader's subshell
# killed before it said its status, and a weigh that could not finish, each
# make the scan rc nonzero and say so on stderr; never a clean read of
# what came before. The key sits in a later file than the first block.
mkdir -p "$TMP/failbin"
for pg_tool in grep sed sort awk; do
  cat >"$TMP/failbin/$pg_tool" <<SHIM
#!/usr/bin/env bash
if [ "\${PG_FAIL_TOOL:-}" = $pg_tool ]; then
  for a; do
    # shellcheck disable=SC2053 # the glob is the point
    if [[ "\$a" == \$PG_FAIL_ARG ]]; then
      # after<N>: the whole output, then a failing exit (a stage that
      # wrote everything and still failed).
      case "\${PG_FAIL_RC:-2}" in after*) $(command -v "$pg_tool") "\$@"; echo "$pg_tool: memory exhausted" >&2; exit "\${PG_FAIL_RC#after}" ;; esac
      echo "$pg_tool: memory exhausted" >&2
      [ "\${PG_FAIL_RC:-2}" != kill ] || kill -KILL "\$PPID"
      exit "\${PG_FAIL_RC:-2}"
    fi
  done
fi
exec $(command -v "$pg_tool") "\$@"
SHIM
  chmod +x "$TMP/failbin/$pg_tool"
done
pg_long="$(head -c 20000 /dev/zero | tr '\0' y)"
printf 'a.txt\n\tclean line one\n\t_password=%s %s\nz.txt\n\tOPENAI_API_KEY=%s\n' "$(pg_rand 12)" "$pg_long" "$PG_SK_LONG" >"$TMP/tagged-c1"
t scan-c1-whole "a.txt z.txt rc0" "$(_wt_scan_tagged "$TMP/tagged-c1" | paste -sd' ') rc$?"
pg_n=0
pg_bad=""
# `((*` is the kind rule's own grep alone (r4, N2): its pattern starts with
# the escapes' group.
for pg_c in "grep -nav 2" "grep -noaE 2" "grep -naiE 2" "sed *.5:* 4" "sort -m 2" "awk *!bad* 2" "grep -noaE kill" "grep -oaiE 2" \
  "sed *.5:* after4" "sort -m after2" "awk *split* 2" "awk *split* kill" "awk *split* after2" "grep ((* 2" "grep ((* kill"; do
  read -r pg_tool pg_arg pg_rc <<<"$pg_c"
  pg_out="$(PATH="$TMP/failbin:$PATH" PG_FAIL_TOOL="$pg_tool" PG_FAIL_ARG="$pg_arg" PG_FAIL_RC="$pg_rc" _wt_scan_tagged "$TMP/tagged-c1" 2>"$TMP/c1.err")"
  pg_r=$?
  if [ "$pg_r" -ne 0 ] && grep -q 'memory exhausted' "$TMP/c1.err" \
    && { [ "$pg_tool" = awk ] || grep -q '^secrets gate: .* failed' "$TMP/c1.err"; }; then
    pg_n=$((pg_n + 1))
  else
    pg_bad="$pg_bad $pg_tool$pg_arg($pg_r:$pg_out)"
  fi
done
t scan-c1-every-reader-fails-closed "15" "$pg_n$pg_bad"
# A block's repeats are dropped before bash reads them (r3, C3), a block at
# a time: the same real key in two files is each file's hit, and a match on
# a tag's own line (a file named with the key) is not what drops the
# file's own line that holds it.
printf 'a.txt\n\t %s\n\t %s\nb.txt\n\t %s\nc %s\n\t %s\n' "$PG_SK_LONG" "$PG_SK_LONG" "$PG_SK_LONG" "$PG_SK_LONG" "$PG_SK_LONG" >"$TMP/tagged-dedupe"
t scan-repeats-dropped-a-block-at-a-time "a.txt b.txt c $PG_SK_LONG" "$(_wt_scan_tagged "$TMP/tagged-dedupe" | paste -sd' ')"
# ... and they cost no bash read: 4 MiB of one placeholder line, repeated.
{ echo d.txt; yes $'\tsk-aaaaaaaaaaaaaaaaaaaa' | head -c 4194304; echo; } >"$TMP/tagged-dense"
pg_t0=$SECONDS
t scan-dense-repeats-clean "rc0" "$(_wt_scan_tagged "$TMP/tagged-dense")rc$?"
t scan-dense-repeats-fast 1 "$((SECONDS - pg_t0 < 8))"
pg_r="$(PATH="$TMP/failbin:$PATH" PG_FAIL_TOOL=grep PG_FAIL_ARG=-oaE _wt_line_secret "x $PG_ZERO" 2>/dev/null; echo $?)"
t line-secret-grep-fails-closed 2 "$pg_r"
pg_r="$(PATH="$TMP/failbin:$PATH" PG_FAIL_TOOL=grep PG_FAIL_ARG=-oaE _wt_name_secret "docs/readme.md" 2>/dev/null; echo $?)"
t name-secret-grep-fails-closed 2 "$pg_r"
# Through the box's own hook: a push whose scan dies is refused unscanned,
# with the gate's reason on its stderr, and lands nothing (r2, C1): the
# token grep (the key in a later file), the file-name read, the ref-name
# weigh (a clean push each but the first). The token grep fails each of the
# gate's three scans: what the push adds, its commits, its tags.
R="$(pg_repo c1)"
pg_n=0
pg_bad=""
# With the name grep gone, the gate cannot weigh its own hit lines for a
# name either: each is said redacted, never shown unweighed.
for pg_c in "-noaE unscanned: the secrets gate could not finish reading what" "-zaiE unscanned: the secrets gate could not read every file name" \
  "-oaE unscanned: (redacted: the gate could not weigh it)"; do
  pg_arg="${pg_c%% *}"
  git -C "$R" checkout -q -B "build/c1$pg_arg" main
  printf 'clean\n' >"$R/a.txt"; printf 'notes, no key\n' >"$R/z.txt"
  [ "$pg_arg" != -noaE ] || printf 'OPENAI_API_KEY=%s\n' "$PG_SK_LONG" >"$R/z.txt"
  git -C "$R" add a.txt z.txt; git -C "$R" commit -qm "c1 $pg_arg"
  PATH="$TMP/failbin:$PATH" PG_FAIL_TOOL=grep PG_FAIL_ARG="$pg_arg" pg_push "$R" fork "build/c1$pg_arg"
  if [ "$PG_RC" -ne 0 ] && [ "$(pg_has "$R.git" "build/c1$pg_arg")" = no ] && [[ "$PG_ERR" == *"${pg_c#* }"* ]] \
    && [[ "$PG_ERR" == *"secrets gate: "*" failed"* ]] && [[ "$PG_ERR" != *"token-shaped"* ]] \
    && { [ "$pg_arg" != -noaE ] || { [[ "$PG_ERR" == *"could not finish reading the commits"* ]] \
      && [[ "$PG_ERR" == *"could not finish reading the tags"* ]]; }; }; then
    pg_n=$((pg_n + 1))
  else
    pg_bad="$pg_bad $pg_arg"
  fi
done
t push-scan-reader-dies-refused 3 "$pg_n$pg_bad"
# The gate's last stage fails closed too (r3, C1): with every `sort -u`
# failing (the scan's, _wt_secret_hits', the gate's own), no hit is left
# to say, and the gate is still rc 2 and says unscanned; never rc 1. The
# box's hook refuses it (only rc 1 is clean), and nothing lands.
R="$(pg_repo c1r3)"
git -C "$R" checkout -q -B build/c1sort main
pg_commit "$R" z.txt "OPENAI_API_KEY=$PG_SK_LONG"
pg_head="$(git -C "$R" rev-parse HEAD)"
PG_HITS="$(printf 'refs/heads/c1sort %s refs/heads/c1sort %040d\n' "$pg_head" 0 \
  | PATH="$TMP/failbin:$PATH" PG_FAIL_TOOL=sort PG_FAIL_ARG=-u _wt_push_gate_hits "$R" "$R.git" 2>/dev/null)"; rc=$?
t gate-last-sort-fails-closed "2 1" "$rc $(grep -c '^unscanned: the secrets gate could not finish (sorting' <<<"$PG_HITS")"
pg_r="$(PATH="$TMP/failbin:$PATH" PG_FAIL_TOOL=sort PG_FAIL_ARG=-u _wt_secret_hits "$R" "log:$pg_head" 2>/dev/null; echo "rc=$?")"
t secret-hits-last-sort-fails-closed "rc=0 1" "$(tail -1 <<<"$pg_r") $(grep -c '^unscanned: the secrets gate could not finish (sorting' <<<"$pg_r")"
# The gate reads its scan's status: one that died is unscanned, never clean.
PG_HITS="$(printf 'refs/heads/c1sort %s refs/heads/c1sort %040d\n' "$pg_head" 0 \
  | { _wt_secret_hits() { return 137; }; _wt_push_gate_hits "$R" "$R.git" 2>/dev/null; })"; rc=$?
t gate-scan-that-dies-unscanned "0 1" "$rc $(grep -c '^unscanned: the secrets gate did not finish reading what this push adds (rc 137)' <<<"$PG_HITS")"
PATH="$TMP/failbin:$PATH" PG_FAIL_TOOL=sort PG_FAIL_ARG=-u pg_push "$R" fork build/c1sort
t hook-gate-not-finished-refused "1 1 no" "$((PG_RC != 0)) $(grep -c 'push BLOCKED by check_secrets — unscanned: the secrets gate could not finish' <<<"$PG_ERR") $(pg_has "$R.git" build/c1sort)"
# A name weigh that fails (its grep, on the one name that holds a mark) is
# unscanned wherever a name is weighed (r3): in a tree a tag names, and a
# ref name the hook's record shows, which is redacted, never shown.
mkdir -p "$TMP/markbin"
cat >"$TMP/markbin/grep" <<SHIM
#!/usr/bin/env bash
case " \$* " in *" -oaE "*)
  in="\$(cat; echo x)"; in="\${in%x}"
  if [[ "\$in" == *"\$PG_FAIL_MARK"* ]]; then echo "grep: memory exhausted" >&2; exit 2; fi
  printf '%s' "\$in" | $(command -v grep) "\$@"; exit ;;
esac
exec $(command -v grep) "\$@"
SHIM
chmod +x "$TMP/markbin/grep"
pg_tree3="$(printf '100644 blob %s\tzq-mark.txt\n' "$(printf 'plain\n' | git -C "$R" hash-object -w --stdin)" | git -C "$R" mktree)"
PG_HITS="$(printf 'refs/tags/tq %s refs/tags/tq %040d\n' "$pg_tree3" 0 \
  | PATH="$TMP/markbin:$PATH" PG_FAIL_MARK=zq-mark _wt_push_gate_hits "$R" "$R.git" 2>/dev/null)"; rc=$?
t tag-to-tree-name-weigh-fails-closed "0 1" "$rc $(grep -c '^unscanned: the secrets gate could not weigh a file name' <<<"$PG_HITS")"
git -C "$R" checkout -q -B build/zq-mark-ref main
pg_commit "$R" ok.txt fine
PATH="$TMP/markbin:$PATH" PG_FAIL_MARK=zq-mark pg_push "$R" fork build/zq-mark-ref
t ref-name-weigh-fails-redacted "1 1 0 no" "$((PG_RC != 0)) $(grep -c 'PUSH BLOCKED check=check_secrets .*refs=(redacted): unscanned: the secrets gate could not weigh a ref name' "$DUTY_DIR/duty.log") $(grep -c 'refs=[^:]*zq-mark' "$DUTY_DIR/duty.log") $(pg_has "$R.git" build/zq-mark-ref)"
# git's status is read on both name lists (r3): the file names the
# commits touch (`log -z --name-only`), and the names they add (`log -z
# --diff-filter=A`, the high-risk block). A git that fails either, with
# nothing written, or is killed with its reader before any status is said,
# is unscanned; never a clean list.
mkdir -p "$TMP/gitnames"
cat >"$TMP/gitnames/git" <<'SHIM'
#!/usr/bin/env bash
case " $* " in *" --name-only "*)
  case " $* " in *" -z "*)
    case " $* " in *" --diff-filter=A "*) w=added ;; *) w=names ;; esac
    [ "$w" != "${PG_GITFAIL:-}" ] || { echo "fatal: simulated" >&2; exit 128; }
    # Killed with the reader that runs it: no status line at all.
    [ "$w-kill" != "${PG_GITFAIL:-}" ] || kill -KILL "$PPID" ;;
  esac ;;
esac
exec "$PG_REAL_GIT" "$@"
SHIM
chmod +x "$TMP/gitnames/git"
pg_head="$(git -C "$R" rev-parse HEAD)"
pg_r=""
for pg_w in names added names-kill added-kill; do
  PG_HITS="$(printf 'refs/heads/b %s refs/heads/b %040d\n' "$pg_head" 0 \
    | PATH="$TMP/gitnames:$PATH" PG_GITFAIL="$pg_w" _wt_push_gate_hits "$R" "$R.git" 2>/dev/null)"
  pg_r="$pg_r $pg_w:$(grep -c '^unscanned: the secrets gate could not read every \(file name this push sends\|name this push adds\)' <<<"$PG_HITS")"
done
t gate-name-lists-git-fails-closed " names:1 added:1 names-kill:1 added-kill:1" "$pg_r"
# The weighers fork nothing (r2, C3): with no command on PATH, a match and
# a keyed value are still weighed, placeholder and real alike.
pg_r=""
for pg_v in "sk-""proj-$(printf 'X%.0s' $(seq 40))" "gh""p_$(printf '0%.0s' $(seq 36))" "gh""p_$(printf 'ab%.0s' $(seq 18))" "\\nsk-""xxxxxxxxxxxxxxxxxxxxxxxx" "xox""b-------------"; do
  PATH=/nonexistent _wt_token_fake "$pg_v" 2>/dev/null && pg_r="$pg_r fake" || pg_r="$pg_r real"
done
for pg_v in "$PG_TOKEN" "gh""p_$(printf 'abc%.0s' $(seq 12))"; do
  PATH=/nonexistent _wt_token_fake "$pg_v" 2>/dev/null && pg_r="$pg_r fake" || pg_r="$pg_r real"
done
for pg_v in aaaaaaaa Ab3dEf7h "QUFBQUFB=="; do
  PATH=/nonexistent _wt_value_fake "$pg_v" 2>/dev/null && pg_r="$pg_r fake" || pg_r="$pg_r real"
done
t weighers-fork-nothing " fake fake fake fake fake real real fake real real" "$pg_r"
# The glued shape's floor (WT_SK_GLUED_MIN, 40): a 39-character body glued
# to a word is a word; at 40 it is a key, when it is mixed case: a
# lower-case letter next to a capital (`aB`, `Ab`) at an offset up to 62
# (#1070 r1, L1: a hex hash or an all-capitals run is not a key). A kind's
# body counts from its first capital, which comes within its first 64
# characters (r1, M1), and an all-lower-case one is kebab. Kebab ids, kinds
# named in words, and the longest dash-free words do not reach it.
pg_39="$(pg_rand 39)"
pg_d() { printf '%*s' "$1" '' | tr ' ' 7; }
pg_l() { printf '%*s' "$1" '' | tr ' ' q; }
for pg_c in "b39 sk-$pg_39" "b40 sk-${pg_39}Q" "p39 sk-proj-Q${pg_39:1}" "p40 sk-proj-Q$pg_39" "plate sk-proj-a-${pg_39:1}" \
  "pcap sk-proj-a-Q$pg_39" "plower sk-proj-$(pg_rand 50 | tr '[:upper:]' '[:lower:]')" \
  "pcap63 sk-proj-$(pg_l 63)Q$pg_39" "pcap64 sk-proj-$(pg_l 64)Q$pg_39" \
  "lu40 sk-aB$(pg_d 38)" "lu39 sk-aB$(pg_d 37)" "ul40 sk-Ab$(pg_d 38)" "at37 sk-$(pg_d 37)aB7" "at37short sk-$(pg_d 37)aB" \
  "at38 sk-$(pg_d 38)aB" "at62 sk-$(pg_d 62)aB" "at63 sk-$(pg_d 63)aB" "hex64 sk-$(pg_d 20)$(pg_l 20)abcdef0123456789abcdef0123" \
  "upper48 sk-$(pg_rand 48 | tr '[:lower:]' '[:upper:]')"; do
  printf '%s\n\tx%s\n' "${pg_c%% *}" "${pg_c#* }"
done >"$TMP/tagged-floor"
printf 'anch20\n\t"sk-%s"\n' "$(pg_rand 20)" >>"$TMP/tagged-floor"
t scan-sk-glued-floor "anch20 at37 at38 at62 b40 lu40 p40 pcap pcap63 ul40" "$(_wt_scan_tagged "$TMP/tagged-floor" | paste -sd' ')"
pg_n=0
for pg_w in task-identifiersarelongerthantwentychars risk-assessmentwithaverylongidentifier01 \
  disk-restart-of-a-stopped-box-at-critical-starts-nothing-and-more-words-here \
  task-proj-setup-and-configuration-of-the-repository-and-its-friends mask-admin-panel-component-renderer-with-a-long-name-v2 \
  risk-svcacct-rotation-plan-for-the-quarter-and-the-one-beyond-it task-None-of-these-words-are-secrets-at-all-truly \
  desk-ant-xyz01-not-a-key-but-a-long-kebab-id-of-words-here ask-internationalizationlocalizationok \
  "the task-list-item-container-variant-$(printf 'x-%.0s' $(seq 40))end" \
  "task-$(printf x | sha1sum | cut -c1-40)" "disk-$(printf x | sha256sum | cut -c1-64)" \
  "kiosk-$(printf y | sha1sum | cut -c1-40).tar.gz" "TASK_ID=task-$(printf z | sha1sum | cut -c1-40)" \
  "/builds/task-$(printf w | sha256sum | cut -c1-64)/out" "DISK-$(printf v | sha256sum | cut -c1-64 | tr a-f A-F)"; do
  pg_n=$((pg_n + 1)); printf 'w%d\n\t%s\n' "$pg_n" "$pg_w"
done >"$TMP/tagged-words"
t scan-sk-glued-words-clean "" "$(_wt_scan_tagged "$TMP/tagged-words" | paste -sd' ')"
# The kinds' placeholders are placeholders, glued, escaped or not, and so
# is `sk-ant-` with no kind; a ref name with a glued key is one, a kebab
# ref is not.
for pg_k in "xsk-""proj-$(printf 'X%.0s' $(seq 48))" "sk-""ant-oat01-$(printf 'x%.0s' $(seq 48))" "\\nsk-""None-$(printf 'X%.0s' $(seq 48))" \
  "\"sk-""ant-$(printf 'x%.0s' $(seq 48))" "xsk-""or-v1-$(printf '0%.0s' $(seq 64))" "%22sk-""$(printf 'X%.0s' $(seq 24))" \
  "\\u001b[0msk-""$(printf 'x%.0s' $(seq 24))"; do
  _wt_line_secret "$pg_k" && pg_r=REFUSED || pg_r=skipped
  t "scan-sk-kind-placeholder-${pg_k:0:12}" skipped "$pg_r"
done
_wt_name_secret "fix/KEYsk-""proj-Q$(pg_rand 45)9aZ" && pg_r=secret || pg_r=MISSED
t name-sk-glued-key-is-a-secret secret "$pg_r"
_wt_name_secret "fix/task-proj-setup-and-configuration-of-the-repository-v2" && pg_r=FLAGGED || pg_r=fine
t name-sk-glued-kebab-is-a-name fine "$pg_r"
# After an escape in a name, the name's own rule still weighs the body: a
# real one is a secret, a kebab one is a name.
_wt_name_secret "docs/%22sk-""Q$(pg_rand 45)9aZ.md" && pg_r=secret || pg_r=MISSED
t name-sk-escaped-key-is-a-secret secret "$pg_r"
_wt_name_secret "docs/%22sk-learn-compatibility-pin-notes.md" && pg_r=FLAGGED || pg_r=fine
t name-sk-escaped-kebab-is-a-name fine "$pg_r"
# One long line of two placeholders, repeated in turn, is weighed once a
# match (#1070: 20,000 weighings took minutes; never adjacent, so `uniq`
# would not do), and a real key after them is still found.
pg_x40="$(printf 'X%.0s' $(seq 40))"
pg_y40="$(printf 'Y%.0s' $(seq 40))"
{ printf 'reps\n\t'; for pg_i in $(seq 1 4000); do printf 'xsk-''proj-Q%s xsk-''proj-Q%s ' "$pg_x40" "$pg_y40"; done; printf '\n'; } >"$TMP/tagged-reps"
SECONDS=0
t scan-repeated-placeholders-clean "" "$(_wt_scan_tagged "$TMP/tagged-reps")"
t scan-repeated-placeholders-quick yes "$([ "$SECONDS" -lt 20 ] && echo yes || echo "no: ${SECONDS}s")"
{ head -c -1 "$TMP/tagged-reps"; printf ' %s\n' "\\n$PG_SK_LONG"; } >"$TMP/tagged-reps2"
t scan-repeated-placeholders-then-real reps "$(_wt_scan_tagged "$TMP/tagged-reps2")"
# Every distinct match on a line is weighed, wherever the real one sits
# (#1070 r1, L3): first, between two placeholders, and after 101 distinct
# placeholders.
{ printf 'first\n\t%s xsk-''proj-Q%s\n' "\\n$PG_SK_LONG" "$pg_x40"
  printf 'between\n\txsk-''proj-Q%s %s xsk-''proj-Q%s\n' "$pg_x40" "\\n$PG_SK_LONG" "$pg_y40"
  printf 'after101\n\t'; for pg_i in $(seq 1 101); do printf 'xsk-''proj-Q%s%s ' "$pg_x40" "$(pg_d "$pg_i" | tr 7 X)"; done
  printf '%s\n' "\\n$PG_SK_LONG"; } >"$TMP/tagged-where"
t scan-every-distinct-match-weighed "after101 between first" "$(_wt_scan_tagged "$TMP/tagged-where" | paste -sd' ')"
# A line made to reach the weigher and fail at every start (#1070 r1, M1):
# `sk-proj-` repeated, glued, and one placeholder token. Unbounded, the
# kind's class ran to the line's end from every start (512 KiB: about 85 s);
# bounded, it is linear.
{ printf 'crafted\n\tx'; yes 'sk-''proj-' | tr -d '\n' | head -c 524288; printf ' ghp_%s\n' "$(pg_d 36 | tr 7 0)"; } >"$TMP/tagged-crafted"
SECONDS=0
t scan-crafted-near-miss-clean "" "$(_wt_scan_tagged "$TMP/tagged-crafted")"
t scan-crafted-near-miss-quick yes "$([ "$SECONDS" -lt 20 ] && echo yes || echo "no: ${SECONDS}s")"
R="$(pg_repo kebab)"
git -C "$R" checkout -qb build/16-kebab
# Half CSS classes, half long kebab ids naming a kind (`task-proj-…`) and
# long dash-free words: none reaches the weigher.
awk 'BEGIN { split("task disk risk ask mask desk", w, " "); split("proj admin svcacct None ant-api03 list", k, " ");
  for (i = 1; i <= 20000; i++)
    if (i % 2) printf ".%s-list-item-container-variant-%d { display: flex; }\n", w[i % 6 + 1], i
    else printf "see #%s-%s-the-quick-brown-fox-jumps-over-the-lazy-dog-again-%d, %s-internationalization%d\n", w[i % 6 + 1], k[i % 6 + 1], i, w[i % 6 + 1], i }' \
  >"$R/styles.css"
git -C "$R" add styles.css; git -C "$R" commit -qm kebab
SECONDS=0
pg_push "$R" fork build/16-kebab
t push-kebab-lines-land "0 yes" "$PG_RC $(pg_has "$R.git" build/16-kebab)"
t push-kebab-lines-quick yes "$([ "$SECONDS" -lt 60 ] && echo yes || echo "no: ${SECONDS}s")"
# Each file's hit is named for its own file (r5, L5): the second file's
# token is never told under the first's name.
R="$(pg_repo twofiles)"
git -C "$R" checkout -qb build/13-two
printf 'a clean line, long enough to be read\n' >"$R/a.txt"
printf 'k=%s\n' "$PG_TOKEN" >"$R/b.txt"
git -C "$R" add a.txt b.txt; git -C "$R" commit -qm two
git -C "$R" rev-parse HEAD >"$TMP/two.revs"
t scan-hit-names-its-own-file "token-shaped content in: b.txt" "$(_wt_secret_hits "$R" "revs:$TMP/two.revs" | grep token-shaped)"
# A name with a space (git ends it with a tab in the diff's header) is named
# as it is, and its token counts for the high-risk name: told once.
R="$(pg_repo spacename)"
git -C "$R" checkout -qb build/14-space
printf 'K=%s\n' "$PG_TOKEN" >"$R/a b.env"
git -C "$R" add -f "a b.env"; git -C "$R" commit -qm space
pg_push "$R" fork build/14-space
t space-name-token-named "1 0" "$(grep -c 'token-shaped content in: a b\.env\(;\|$\)' <<<"$PG_ERR") $(grep -c 'blocked:' <<<"$PG_ERR")"
# The scan's scratch ends with a line of its own (r5, L1): a writer past
# the scratch's cap that swallows its EFBIG (busybox awk; here a stand-in
# that drops awk's EFBIG and exits 0) leaves it cut short, `unscanned`,
# never clean.
mkdir -p "$TMP/swallow"
PG_REAL_AWK="$(command -v awk)"; export PG_REAL_AWK
# Its own errors pass, with its status; a write past the cap is dropped
# silently, status 0, as busybox awk does, and the rest of its input is
# still read: gawk stops reading at its EFBIG (mawk does not), and the
# writer upstream, cut off, would fail the scan before its end line is
# ever looked at.
cat >"$TMP/swallow/awk" <<'SWALLOW'
#!/bin/bash
e="$(mktemp)"; "$PG_REAL_AWK" "$@" 2>"$e"; rc=$?
if grep -qi 'file too large' "$e"; then rm -f "$e"; [ -t 0 ] || cat >/dev/null; exit 0; fi
cat "$e" >&2; rm -f "$e"; exit "$rc"
SWALLOW
chmod +x "$TMP/swallow/awk"
R="$(pg_repo swallow)"
git -C "$R" checkout -qb build/15-swallow
yes 'abcdefghijklmnopqrst' | head -c 200000 >"$R/a.txt"
printf 'k=%s\n' "$PG_TOKEN" >"$R/z.txt"
git -C "$R" add a.txt z.txt; git -C "$R" commit -qm fill
git -C "$R" rev-parse HEAD >"$TMP/swallow.revs"
pg_hits="$( (ulimit -f 64; trap '' XFSZ; PATH="$TMP/swallow:$PATH" _wt_secret_hits "$R" "revs:$TMP/swallow.revs") 2>/dev/null)"
t scan-cut-short-unscanned 1 "$(grep -c "^unscanned: the scan's scratch was cut short (what revs:" <<<"$pg_hits")"
t scan-cut-short-not-clean 1 "$(grep -c . <<<"${pg_hits:-}" | awk '{ print ($1 > 0) }')"
pg_hits="$( (ulimit -f 1024; trap '' XFSZ; PATH="$TMP/swallow:$PATH" _wt_secret_hits "$R" "revs:$TMP/swallow.revs") 2>/dev/null)"
t scan-under-cap-whole "token-shaped content in: z.txt" "$pg_hits"
t scan-end-line-checked "0 1 1" "$(f="$TMP/end-chk"; e="$(_wt_scan_end)"; printf 'a\n\tb\n\n%s\n' "$e" >"$f"; _wt_scan_whole "$f" "$e"; r1=$?
  printf 'a\n\tb\n\n%s' "$e" >"$f"; _wt_scan_whole "$f" "$e"; r2=$?; printf 'a\n\tb\n' >"$f"; _wt_scan_whole "$f" "$e"; echo "$r1 $r2 $?")"
# One line of MiBs is never handed to bash's regex whole (r5, L6): a keyed
# value past WT_SCAN_MAX_LINE is a hit at once, fail-closed; a long line of
# placeholders is weighed match by match, and a real value after them found.
{ printf 'long\n\t'; head -c 4194304 /dev/zero | tr '\0' 'a' | sed 's/^/_auth=/'; printf '\n'; } >"$TMP/tagged-long"
SECONDS=0
t scan-long-keyed-line-hit long "$(_wt_scan_tagged "$TMP/tagged-long")"
t scan-long-keyed-line-quick yes "$([ "$SECONDS" -lt 60 ] && echo yes || echo "no: ${SECONDS}s")"
{ printf 'fakes\n\t'; for pg_i in $(seq 1 2000); do printf '_auth=xxxxxxxx '; done; printf '\n'; } >"$TMP/tagged-fakes"
t scan-long-line-of-placeholders-clean "" "$(_wt_scan_tagged "$TMP/tagged-fakes")"
{ head -c -1 "$TMP/tagged-fakes"; printf ' "auth": "%s"\n' "$(pg_rand 24)"; } >"$TMP/tagged-fakes2"
t scan-long-line-real-after-placeholders fakes "$(_wt_scan_tagged "$TMP/tagged-fakes2")"
R="$(pg_repo binary)"
git -C "$R" checkout -qb build/6-bin
{ head -c 2000 /dev/urandom; printf '\n%s' "$PG_TOKEN"; head -c 2000 /dev/urandom; } >"$R/blob.bin"
git -C "$R" add blob.bin; git -C "$R" commit -qm blob
PG_RC=0
PG_ERR="$(cd "$R" && unset LC_ALL && LANG=C.UTF-8 env "${PG_ENV[@]}" git push fork build/6-bin 2>&1 >/dev/null)" || PG_RC=$?
t binary-token-push-refused 1 "$(grep -c 'push REFUSED by check_secrets — token-shaped content in: blob.bin' <<<"$PG_ERR")"

# --- a fetch that times out takes its remote helper with it (#1006 r3) -------------
mkdir -p "$TMP/bin"
cat >"$TMP/bin/git-remote-hang" <<'HANG'
#!/bin/sh
sleep 1000 &
echo $! >"$PG_HANG_PID"
wait
HANG
chmod +x "$TMP/bin/git-remote-hang"
export PG_HANG_PID="$TMP/hang.pid"
pg_t0="$(date +%s)"
PATH="$TMP/bin:$PATH" WT_GATE_FETCH_TIMEOUT=2 _wt_gate_fetch "$R" "hang::x" refs/crew-push-gate/cache/hang 2>/dev/null; rc=$?
t fetch-timeout-fails "yes" "$([ "$rc" -ne 0 ] && echo yes || echo no)"
t fetch-timeout-in-time yes "$([ $(($(date +%s) - pg_t0)) -lt 30 ] && echo yes || echo no)"
pg_hp="$(cat "$PG_HANG_PID" 2>/dev/null)"
t fetch-timeout-helper-read yes "$([ -n "$pg_hp" ] && echo yes || echo no)"
t fetch-timeout-kills-the-helpers-group no "$([ -n "$pg_hp" ] && kill -0 "$pg_hp" 2>/dev/null && echo yes || echo no)"
[ -z "$pg_hp" ] || kill "$pg_hp" 2>/dev/null
# A helper that ignores TERM (so does its child: an ignored signal is
# inherited) outlives timeout; the gate kills the group itself (#1006 r4).
cat >"$TMP/bin/git-remote-stubborn" <<'HANG'
#!/bin/sh
trap '' TERM
sleep 1000 &
echo $! >"$PG_HANG_PID"
wait
HANG
chmod +x "$TMP/bin/git-remote-stubborn"
rm -f "$PG_HANG_PID"
PATH="$TMP/bin:$PATH" WT_GATE_FETCH_TIMEOUT=2 _wt_gate_fetch "$R" "stubborn::x" refs/crew-push-gate/cache/hang 2>/dev/null
pg_hp="$(cat "$PG_HANG_PID" 2>/dev/null)"
t fetch-timeout-stubborn-helper-read yes "$([ -n "$pg_hp" ] && echo yes || echo no)"
t fetch-timeout-kills-a-helper-ignoring-term no "$([ -n "$pg_hp" ] && kill -0 "$pg_hp" 2>/dev/null && echo yes || echo no)"
[ -z "$pg_hp" ] || kill -KILL "$pg_hp" 2>/dev/null

# --- one bad ref refuses the whole push ------------------------------------------
R="$(pg_repo multi)"
git -C "$R" checkout -qb good; pg_commit "$R" g g
git -C "$R" checkout -qb bad main; pg_commit "$R" b "k=$PG_TOKEN"
pg_push "$R" fork good bad
t multi-ref-refused 1 "$PG_RC"
t multi-ref-good-not-pushed-either no "$(pg_has "$R.git" good)"
pg_push "$R" --all fork
t push-all-refused 1 "$PG_RC"

# --- what a remote already holds is not read again ---------------------------------
R="$(pg_repo published)"
git -C "$R" checkout -qb build/6-pub
pg_commit "$R" old "k=$PG_TOKEN"
git -C "$R" push -q fork build/6-pub 2>/dev/null
pg_commit "$R" new n
pg_push "$R" fork build/6-pub
t published-history-not-reread 0 "$PG_RC"
t published-history-push-lands "$(git -C "$R" rev-parse HEAD)" "$(git -C "$R.git" rev-parse refs/heads/build/6-pub)"
pg_push "$R" fork build/6-pub:refs/heads/build/6-copy
t published-commit-new-name-goes 0 "$PG_RC"
pg_push "$R" fork :build/6-copy
t delete-goes 0 "$PG_RC"
t delete-lands no "$(pg_has "$R.git" build/6-copy)"

# The remote's tip is a commit this clone never had: its history is still
# subtracted (it is fetched into a private namespace for the run). The
# upstream carries a token-shaped fixture the builder's branch is built on.
git init -q --bare "$TMP/gh/o/up.git"
git clone -q "$TMP/gh/o/up.git" "$TMP/upwork" 2>/dev/null
pg_commit "$TMP/upwork" fixture.sh "FIXTURE=$PG_TOKEN"
git -C "$TMP/upwork" push -q origin HEAD:main 2>/dev/null
git init -q --bare "$TMP/tipfork.git"
git clone -q "$TMP/gh/o/up.git" "$TMP/tip" 2>/dev/null
git -C "$TMP/tip" remote add fork "$TMP/tipfork.git"
pg_commit "$TMP/upwork" later.txt later
git -C "$TMP/upwork" push -q origin HEAD:main 2>/dev/null
git -C "$TMP/upwork" push -q "$TMP/tipfork.git" HEAD:main 2>/dev/null
t tip-not-local-fixture "no" "$(git -C "$TMP/tip" cat-file -e "$(git -C "$TMP/upwork" rev-parse HEAD)" 2>/dev/null && echo yes || echo no)"
git -C "$TMP/tip" checkout -qb build/7-tip
pg_commit "$TMP/tip" mine.txt mine
pg_push "$TMP/tip" fork build/7-tip
t target-tip-not-local-subtracted 0 "$PG_RC"
t target-tip-not-local-lands yes "$(pg_has "$TMP/tipfork.git" build/7-tip)"
t target-tip-only-cache-refs 0 "$(git -C "$TMP/tip" for-each-ref --format='%(refname)' refs/crew-push-gate/ | grep -cv '^refs/crew-push-gate/cache/')"
# To a fork that has none of it, the upstream's tips are what subtract it.
git init -q --bare "$TMP/tipfork2.git"
git -C "$TMP/tip" remote add fork2 "$TMP/tipfork2.git"
pg_push "$TMP/tip" fork2 build/7-tip
t upstream-unset-reads-upstream-history 1 "$PG_RC"
git -C "$TMP/tip" config crew.fork-upstream o/up
pg_push "$TMP/tip" fork2 build/7-tip
t upstream-tip-not-local-subtracted 0 "$PG_RC"
# An upstream that cannot be read: refused as unknown, never "rewrite".
git -C "$TMP/tip" config crew.fork-upstream o/missing
pg_commit "$TMP/tip" more.txt more
pg_push "$TMP/tip" fork build/7-tip
t upstream-unreadable-refused 1 "$PG_RC"
t upstream-unreadable-says-so 1 "$(grep -c 'could not establish what upstream o/missing already has' <<<"$PG_ERR")"
t upstream-unreadable-no-rewrite 0 "$(grep -c 'rewrite' <<<"$PG_ERR")"
t upstream-unreadable-not-a-secret 1 "$(grep -c 'PUSH BLOCKED check=check_secrets remote=fork .*upstream o/missing' "$DUTY_DIR/duty.log")"

# --- a shallow clone: what lies below its boundary is unknown -----------------------
git clone -q --depth 1 "file://$TMP/gh/o/up.git" "$TMP/shallow" 2>/dev/null
git init -q --bare "$TMP/shallowfork.git"
git -C "$TMP/shallow" checkout -qb build/8-shallow
pg_commit "$TMP/shallow" s.txt s
pg_push "$TMP/shallow" "$TMP/shallowfork.git" build/8-shallow
t shallow-refused 1 "$PG_RC"
t shallow-says-so 1 "$(grep -c 'shallow clone' <<<"$PG_ERR")"
t shallow-no-rewrite 0 "$(grep -c 'rewrite' <<<"$PG_ERR")"
# Pushed where the boundary's history is already held, it goes.
pg_push "$TMP/shallow" origin build/8-shallow
t shallow-onto-its-origin-goes 0 "$PG_RC"

# --- fail closed: a target that cannot be read, never a credential shown ------------
PG_HITS="$(printf 'refs/heads/x %s refs/heads/x %s\n' "$(git -C "$R" rev-parse HEAD)" 0000000000000000000000000000000000000000 \
  | _wt_push_gate_hits "$R" "file://user:SeCrEtPw@$TMP/no-such-remote.git")"; rc=$?
t unreadable-target-is-a-hit 0 "$rc"
t unreadable-target-says-so 1 "$(grep -c '^unknown: could not establish what' <<<"$PG_HITS")"
t unreadable-target-no-credential 0 "$(grep -c 'SeCrEtPw' <<<"$PG_HITS")"

# --- the repository's own hooks still run ------------------------------------------
R="$(pg_repo chain)"
mkdir -p "$R/.git/hooks"
# shellcheck disable=SC2016 # the hook expands it, not this suite
printf '#!/bin/sh\ncat >"%s/pre-push.in"\necho ran >"%s/pre-push.ran"\necho "${LC_ALL-unset}" >"%s/pre-push.lc"\n' "$TMP" "$TMP" "$TMP" >"$R/.git/hooks/pre-push"
chmod +x "$R/.git/hooks/pre-push"
git -C "$R" checkout -qb build/9-chain; pg_commit "$R" c c
pg_push "$R" fork build/9-chain
t chain-push-goes 0 "$PG_RC"
t chain-own-pre-push-ran ran "$(cat "$TMP/pre-push.ran" 2>/dev/null)"
t chain-own-pre-push-got-the-refs 1 "$(grep -c "^refs/heads/build/9-chain $(git -C "$R" rev-parse HEAD) refs/heads/build/9-chain 0\\{40\\}$" "$TMP/pre-push.in" 2>/dev/null)"
# The checks read bytes (LC_ALL=C); the repository's own hook gets the
# caller's locale back (#1006 r4).
pg_commit "$R" lc1 lc1
(cd "$R" && env -u LC_ALL "${PG_ENV[@]}" git push -q fork build/9-chain 2>/dev/null)
t chain-own-hook-locale-unset unset "$(cat "$TMP/pre-push.lc" 2>/dev/null)"
pg_commit "$R" lc2 lc2
(cd "$R" && LC_ALL=POSIX env "${PG_ENV[@]}" git push -q fork build/9-chain 2>/dev/null)
t chain-own-hook-locale-kept POSIX "$(cat "$TMP/pre-push.lc" 2>/dev/null)"
printf '#!/bin/sh\nexit 7\n' >"$R/.git/hooks/pre-push"
pg_commit "$R" d d
pg_push "$R" fork build/9-chain
t chain-own-refusal-stands 1 "$PG_RC"
mkdir -p "$R/.husky"
printf '#!/bin/sh\necho ran >"%s/pre-commit.ran"\n' "$TMP" >"$R/.husky/pre-commit"; chmod +x "$R/.husky/pre-commit"
git -C "$R" config core.hooksPath .husky
printf 'e\n' >"$R/e"; git -C "$R" add e
(cd "$R" && env "${PG_ENV[@]}" git commit -qm e)
t chain-local-hookspath-pre-commit-ran ran "$(cat "$TMP/pre-commit.ran" 2>/dev/null)"

# --- the ready check (#981): never a push to a READY pull request -------------------
# The gate's last check runs ready-push-check.sh; a non-zero exit blocks the
# push with its reason. GitHub here is a pair of remotes over a fake ssh (the
# hook is given the remote's URL, which must name owner/repo) and a gh stub
# answering the PR lookup: PG_RPC=ready|draft|none.
mkdir -p "$TMP/ssh-root/up" "$TMP/ssh-root/me" "$TMP/rpc-bin"
# shellcheck disable=SC2016  # the fake ssh script's own $1 and $(...), written literally
printf '#!/bin/sh\nshift\nexec sh -c "$(printf %%s "$1" | sed "s#'"'"'/#'"'"'%s/#")"\n' "$TMP/ssh-root" >"$TMP/fake-ssh"
cat >"$TMP/rpc-bin/gh" <<'GH'
#!/bin/sh
printf '%s\n' "$*" >>"$PG_RPC_CALLS"
[ "$1 $2" = "pr list" ] || exit 1
case "$PG_RPC" in
  none) echo '[]' ;;
  ready|draft) printf '[{"number":7,"isDraft":%s,"headRepository":{"name":"repo"},"headRepositoryOwner":{"login":"me"}}]\n' \
    "$([ "$PG_RPC" = draft ] && echo true || echo false)" ;;
  *) exit 1 ;;
esac
GH
chmod +x "$TMP/fake-ssh" "$TMP/rpc-bin/gh"
export PG_RPC_CALLS="$TMP/rpc-calls"
git init -q --bare "$TMP/ssh-root/up/repo.git"; git init -q --bare "$TMP/ssh-root/me/repo.git"
R="$TMP/rpc"; git init -q "$R"; pg_commit "$R" README.md hello init
git -C "$R" remote add origin ssh://gh.invalid/up/repo.git
git -C "$R" remote add fork ssh://gh.invalid/me/repo.git
git -C "$R" checkout -qb build/12-rpc; pg_commit "$R" a.sh a
# pg_rpc_push STATE — push build/12-rpc to the fork with its PR in STATE.
pg_rpc_push() {
  : >"$PG_RPC_CALLS"
  PG_RC=0
  PG_ERR="$(cd "$R" && PATH="$TMP/rpc-bin:$PATH" PG_RPC="$1" READY_PUSH_RECHECK_SECONDS=0 \
    GIT_SSH_COMMAND="$TMP/fake-ssh" GIT_SSH_VARIANT=simple \
    env "${PG_ENV[@]}" git push fork build/12-rpc 2>&1 >/dev/null)" || PG_RC=$?
}
PG_BEFORE="$(pg_lines 'PUSH REFUSED')"
pg_rpc_push ready
t ready-pr-push-blocked "1 no" "$PG_RC $(pg_has "$TMP/ssh-root/me/repo.git" build/12-rpc)"
t ready-pr-push-says-why 1 "$(grep -c '^crew push gate: push BLOCKED by check_ready_pr — up/repo#7 is READY for review; a ready PR is never pushed to (#981)\.$' <<<"$PG_ERR")"
t ready-pr-push-names-the-undo 1 "$(grep -c '^    gh pr ready 7 -R up/repo --undo$' <<<"$PG_ERR")"
t ready-pr-push-blocked-line 1 "$(grep -c 'PUSH BLOCKED check=check_ready_pr remote=fork url=ssh://gh.invalid/me/repo.git refs=refs/heads/build/12-rpc: up/repo#7 is READY' "$DUTY_DIR/duty.log")"
t ready-pr-push-is-no-secret "$PG_BEFORE" "$(pg_lines 'PUSH REFUSED')"
t ready-pr-looked-up-by-branch 2 "$(grep -c '^pr list -R up/repo --state open --head build/12-rpc ' "$PG_RPC_CALLS")"
pg_rpc_push draft
t draft-pr-push-goes "0 yes" "$PG_RC $(pg_has "$TMP/ssh-root/me/repo.git" build/12-rpc)"
t draft-pr-push-says-nothing 0 "$(grep -c 'BLOCKED\|REFUSED\|ready-push-check' <<<"$PG_ERR")"
pg_commit "$R" b.sh b
pg_rpc_push none
t no-pr-push-goes-and-warns "0 1" "$PG_RC $(grep -c '^ready-push-check: warning: no open pull request for me/repo:build/12-rpc in up/repo; not checked$' <<<"$PG_ERR")"
# The order is kept: a secret on a ready PR is refused as a secret, before
# GitHub is asked.
pg_commit "$R" k "k=$PG_TOKEN"
pg_rpc_push ready
t ready-pr-secret-refused-first "1 1 0" "$PG_RC $(grep -c 'push REFUSED by check_secrets' <<<"$PG_ERR") $(wc -l <"$PG_RPC_CALLS")"
unset PG_RPC_CALLS

# --- the checks contract: a second check -----------------------------------------
# An engine copy whose list carries two more checks: one that `exit`s 0 (it
# must end only itself) and one that refuses for a reason that is not a secret.
mkdir -p "$TMP/eng/bin"; ln -s "$SHARED/lib" "$TMP/eng/lib"
awk '/^PRE_PUSH_CHECKS=/{
       print "check_exits() { exit 0; }"
       print "check_ready() { echo \"PR #7 is ready for review: no push onto it\"; echo \"Convert it to draft first.\"; return 3; }"
       print "PRE_PUSH_CHECKS=(check_secrets check_exits check_ready)"; next }
     { print }' "$SHARED/bin/push-gate.sh" >"$TMP/eng/bin/push-gate.sh"
chmod +x "$TMP/eng/bin/push-gate.sh"
bash "$TMP/eng/bin/push-gate.sh" --install "$TMP/eng-hooks"
R="$(pg_repo checks)"
git -C "$R" checkout -qb build/10-ready; pg_commit "$R" r r
PG_BEFORE="$(pg_lines 'PUSH REFUSED')"
PG_RC=0; PG_ERR="$(cd "$R" && GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0="$TMP/eng-hooks" git push fork build/10-ready 2>&1 >/dev/null)" || PG_RC=$?
t second-check-refuses 1 "$PG_RC"
t second-check-nothing-pushed no "$(pg_has "$R.git" build/10-ready)"
t second-check-says-why 1 "$(grep -c 'push BLOCKED by check_ready — PR #7 is ready for review' <<<"$PG_ERR")"
t second-check-advice 1 "$(grep -c '^  Convert it to draft first.$' <<<"$PG_ERR")"
t second-check-blocked-line 1 "$(grep -c 'PUSH BLOCKED check=check_ready ' "$DUTY_DIR/duty.log")"
t second-check-rc3-is-no-secret "$PG_BEFORE" "$(pg_lines 'PUSH REFUSED')"

# --- the sentinel raises it, from the real line, through the real ingestion -------
PG_FLEET="$TMP/fleet"; mkdir -p "$PG_FLEET/store" "$TMP/state/sentinel"
printf 'a-build claude builder\n' >"$PG_FLEET/fleet.roster"
# A line that only quotes the words is not the gate's.
printf '%s WARN: a PR title said PUSH REFUSED check=x\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" >>"$DUTY_DIR/duty.log"
pg_sentinel() { # STEP — probe the box, ingest, run the sentinel; prints its push-refused finding
  ( cd "$HOME" && PROBE_FULL=1 PROBE_LOG_FROM=1 bash "$ROOT/fleet-floor/server/probe.sh" </dev/null 2>/dev/null ) >"$TMP/pull.rec"
  python3 - "$ROOT/fleet-floor/server" "$PG_FLEET" "$TMP/state" "$TMP/pull.rec" "$1" <<'PY'
import json, os, sys
sys.path.insert(0, sys.argv[1])
from floor import store, sentinel
fleet, state, rec, step = sys.argv[2:6]
store.ingest_record("a-build", open(rec, encoding="utf-8", errors="replace").read(),
                    path=os.path.join(fleet, "store", "fleet.sqlite"))
if step == "dismiss":
    found = json.load(open(os.path.join(state, "sentinel", "findings.json")))
    acks = {"push-refused:a-build": found["push-refused:a-build"]["since"]}
    json.dump(acks, open(os.path.join(state, "sentinel", "acks.json"), "w"))
out, opened, cleared = sentinel.run({"f": fleet}, state, {})
f = out.get("push-refused:a-build")
print("none" if not f else "%s %s %s %s" % (f["severity"], f["needs_human"],
      all(" PUSH REFUSED check=" in l and "WARN:" not in l for l in f["evidence"]["lines"]),
      "opened" if any(o["id"] == f["id"] for o in opened) else "standing"))
PY
}
t sentinel-opens-push-refused "warn True True opened" "$(pg_sentinel open)"
t sentinel-keeps-it-open "warn True True standing" "$(pg_sentinel again)"
t sentinel-dismissed-clears "none" "$(pg_sentinel dismiss)"
t sentinel-dismissed-stays-closed "none" "$(pg_sentinel again)"
sleep 1
R="$(pg_repo later)"; git -C "$R" checkout -qb build/11-later; pg_commit "$R" k "k=$PG_TOKEN"
pg_push "$R" fork build/11-later
t sentinel-a-new-refusal-reopens "warn True True opened" "$(pg_sentinel again)"
t sentinel-ignores-quoted-lines 0 "$(python3 -c 'import json,sys; f=json.load(open(sys.argv[1])); print(sum("WARN:" in l for l in f["push-refused:a-build"]["evidence"]["lines"]))' "$TMP/state/sentinel/findings.json")"

# --- the builder is told -----------------------------------------------------------
t gate-script-never-written-through same "$(cmp -s "$PG_GATE" "$TMP/gate.orig" && echo same || echo CHANGED)"
t prompt-names-the-gate 1 "$(grep -c "Every push runs crew's secrets gate first" "$SHARED/prompts/fragment-wt-rules.txt")"

suite_finish
