#!/usr/bin/env bash
# shared/test/mirror.sh — the host copy of the repo and its read channel
# (#1024 PR 1), with no host, no box and no network.
#
# "GitHub" is a directory of local bare repos (CREW_MIRROR_GITHUB). `box` is a
# stub that runs the command it is handed locally, with HOME and DUTY_DIR set
# to that box's own scratch directory, so the REAL box half
# (shared/bin/crew-mirror-recv.sh) answers the REAL host half
# (shared/lib/host/mirror.sh) through the REAL door (box_in, stamp mode).
#
# Subjects: the switch (off: nothing is made); the copy's place, per fleet,
# and its refusal of a repository the fleet does not name; the fetch (heads,
# tags, pull heads, the default branch) and its credential (the host's, from
# the environment, never stored); the first feed (the seed); a feed with
# nothing new (one exec, no bundle); a feed after a push, a delete and a force
# push (only the delta, refs exactly the copy's); a replica the agent changed
# (set back); the receiver's refusals (a malformed feed, a ref outside the
# three namespaces, objects missing — nothing moves); the box's checkout
# (cloned from the replica, fetching it, pushing to GitHub, a pull head as
# origin/pr/N, put back when the switch goes off, and no GitHub read while it
# waits for the first feed); and the tick's pass (running members only).
#
# The cli/crew source lines below are matched as text, `$` and all.
# shellcheck disable=SC2016
# shellcheck source=shared/test/lib.sh
source "$(dirname "$0")/lib.sh"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
unset CREW_CONFIG_DIR CREW_EXPECT_OPERATOR_CONFIG
unset GH_TOKEN GITHUB_TOKEN
export XDG_CONFIG_HOME="$TMP/xdg-empty"
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.invalid GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.invalid
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL="$TMP/gitconfig"
: >"$GIT_CONFIG_GLOBAL"
export CREW_BOX_ENTRY_MODE=stamp

# --- "GitHub": acme/app with main, a feature branch, a tag and a PR head ----
GH="$TMP/github"
mkdir -p "$GH/acme" "$GH/other"
git init -q --bare -b main "$GH/acme/app.git"
git init -q --bare -b main "$GH/other/secret.git"
W="$TMP/upstream-work"
git init -q -b main "$W"
commit() { printf '%s\n' "$2" >"$W/$1" && git -C "$W" add "$1" && git -C "$W" commit -qm "$2"; }
commit a.txt one
commit b.txt two
git -C "$W" tag -a v1 -m v1
git -C "$W" push -q "$GH/acme/app.git" main v1
git -C "$W" checkout -qb feat
commit c.txt feat
git -C "$W" push -q "$GH/acme/app.git" feat feat:refs/pull/7/head
git -C "$W" checkout -q main
git -C "$W" push -q "$GH/other/secret.git" main
export CREW_MIRROR_GITHUB="$GH"

# --- the host side -----------------------------------------------------------
export CREW_ROOT="$ROOT"
CONFIG_DIR="$TMP/fleet-a"
mkdir -p "$CONFIG_DIR"
printf '# work\nacme/app\n' >"$CONFIG_DIR/repos.txt"
: >"$CONFIG_DIR/fleet.conf"
printf 'b1 claude builder\nb2 claude builder\n' >"$CONFIG_DIR/fleet.roster"
HOST_STATE_DIR="$TMP/state"
STUB_BOXES="$TMP/boxes"
export STUB_BOXES
mkdir -p "$TMP/bin" "$STUB_BOXES"
cat >"$TMP/bin/box" <<'BOX'
#!/usr/bin/env bash
# The stub door: `box exec BOX -- CMD...` runs CMD here, as that box.
[ "${1:-}" = exec ] || { echo "stub box: only exec" >&2; exit 9; }
shift; b="$1"; shift; [ "${1:-}" = -- ] && shift
[ ! -e "$STUB_BOXES/$b.down" ] || { echo "Error: Instance is not running" >&2; exit 1; }
mkdir -p "$STUB_BOXES/$b/duty/bin"
recv="$CREW_ROOT/shared/bin/crew-mirror-recv.sh"
[ ! -e "$STUB_BOXES/$b.recv" ] || recv="$STUB_BOXES/$b.recv"
ln -sf "$recv" "$STUB_BOXES/$b/duty/bin/crew-mirror-recv.sh"
printf '%s %s\n' "$b" "$*" >>"$STUB_BOXES/exec.log"
export HOME="$STUB_BOXES/$b" DUTY_DIR="$STUB_BOXES/$b/duty"
exec "$@"
BOX
chmod +x "$TMP/bin/box"
export PATH="$TMP/bin:$PATH"
FLEET_ID="fleet-a"
# shellcheck source=shared/lib/box-entry.sh
source "$SHARED/lib/box-entry.sh"
# shellcheck source=shared/lib/host/mirror.sh
source "$SHARED/lib/host/mirror.sh"
read_roster() { grep -vE '^[[:space:]]*(#|$)' "$CONFIG_DIR/fleet.roster"; }
box_state() { if [ -e "$STUB_BOXES/$1.down" ]; then echo stopped; else echo running; fi; }
execs() { if [ -f "$STUB_BOXES/exec.log" ]; then grep -c "^$1 " "$STUB_BOXES/exec.log"; else echo 0; fi; }
# within SECS CMD… — CMD in its own process group, killed past SECS: a hang
# is a failing test (its output says TIMEOUT), never a suite that hangs.
within() {
  local secs="$1" p rc=0
  shift
  set -m
  ( "$@" ) &
  p=$!
  set +m
  if ! timeout "$secs" tail --pid="$p" -f /dev/null; then
    kill -9 -- "-$p" 2>/dev/null
    wait "$p" 2>/dev/null
    echo "TIMEOUT after ${secs}s: $*"
    return 124
  fi
  wait "$p" || rc=$?
  return "$rc"
}
replica() { printf '%s/%s/duty/mirror/%s.git' "$STUB_BOXES" "$1" "$2"; }
refs_of() { git -C "$1" for-each-ref --format='%(objectname) %(refname)' refs/heads refs/tags refs/pull; }
COPY="$HOST_STATE_DIR/mirrors/fleet-a/acme/app.git"

# 1. The switch: off by default, and off makes nothing.
t switch-off-by-default off "$(mirror_enabled && echo on || echo off)"
mirror_pass 0 >/dev/null 2>&1
t switch-off-makes-nothing absent "$([ -e "$HOST_STATE_DIR/mirrors" ] && echo present || echo absent)"
t switch-off-feeds-nothing 0 "$(execs b1)"
echo 'HOST_MIRROR=1' >>"$CONFIG_DIR/fleet.conf"
t switch-on on "$(mirror_enabled && echo on || echo off)"

# 2. The copy's place: per fleet, and only for the fleet's own repository.
t path-per-fleet "$COPY" "$(mirror_path acme/app)"
t path-refuses-other-repo 2 "$(mirror_path other/secret >/dev/null 2>&1; echo $?)"
t path-refuses-traversal 2 "$(mirror_path ../x >/dev/null 2>&1; echo $?)"
t feed-refuses-other-repo 2 "$(within 120 mirror_feed b1 other/secret >/dev/null 2>&1; echo $?)"
t feed-other-repo-no-exec 0 "$(execs b1)"
t path-fleet-repo-wins "other/secret" "$(printf 'FLEET_REPO=other/secret\n' >>"$CONFIG_DIR/fleet.conf"; mirror_repos | paste -sd' ' -)"
sed -i '/^FLEET_REPO=/d' "$CONFIG_DIR/fleet.conf"

# 3. The fetch, as the host: branches, tags, pull heads, the default branch.
within 120 mirror_sync acme/app 2>"$TMP/sync.err"
t sync-ok 0 "$?"
t sync-heads "refs/heads/feat refs/heads/main refs/pull/7/head refs/tags/v1" \
  "$(git -C "$COPY" for-each-ref --format='%(refname)' | sort | paste -sd' ' -)"
t sync-head-symref refs/heads/main "$(git -C "$COPY" symbolic-ref HEAD)"
t sync-stamped yes "$([ -s "$COPY.synced" ] && echo yes || echo no)"

# The host's credential: handed to git through the environment by a helper,
# never written to the copy's config, and gh's own login when there is no App.
engine_token() { ENGINE_TOKEN="ghs_HOSTTOKEN"; ENGINE_LAST_ERROR=""; }
mirror_git_auth acme/app
fill="$(printf 'protocol=https\nhost=github.com\npath=acme/app.git\n\n' \
  | CREW_MIRROR_TOKEN="$MIRROR_TOKEN" git "${MIRROR_AUTH[@]}" credential fill 2>/dev/null)"
t auth-helper-gives-host-token "password=ghs_HOSTTOKEN" "$(grep '^password=' <<<"$fill")"
t auth-token-not-in-argv absent "$(case "${MIRROR_AUTH[*]}" in *ghs_HOSTTOKEN*) echo present ;; *) echo absent ;; esac)"
within 120 mirror_sync acme/app 2>/dev/null
t auth-token-not-stored absent "$(grep -rqs ghs_HOSTTOKEN "$COPY" "$HOST_STATE_DIR" && echo present || echo absent)"
engine_token() { ENGINE_TOKEN="-"; ENGINE_LAST_ERROR=""; }
mirror_git_auth acme/app
t auth-no-app-uses-gh-login '!gh auth git-credential' "$(printf '%s\n' "${MIRROR_AUTH[@]}" | sed -n 's/^credential.helper=//p' | tail -1)"
# shellcheck disable=SC2317  # called by mirror_git_auth, through the sync
engine_token() { ENGINE_LAST_ERROR="the App cannot read acme"; return 1; }
t auth-app-refusal-fails-sync 1 "$(rm -f "$COPY.synced"; within 120 mirror_sync acme/app >/dev/null 2>&1; echo $?)"
unset -f engine_token

# 4. The first feed: the seed, then current.
out="$(within 120 mirror_feed b1 acme/app 2>&1)"
t first-feed-seeded "mirror: b1: acme/app current (seeded," "${out%% [0-9]* bytes)}"
t first-feed-refs-equal "$(refs_of "$COPY")" "$(refs_of "$(replica b1 acme/app)")"
t first-feed-head refs/heads/main "$(git -C "$(replica b1 acme/app)" symbolic-ref HEAD)"
t seed-one-dir yes "$([ -L "$COPY.seed" ] && [ "$(dirname "$(readlink -f "$COPY.seed")")" = "$COPY.seeds.d" ] && echo yes || echo no)"
t seed-cached yes "$([ -s "$COPY.seed/bundle" ] && [ -s "$COPY.seed/refs" ] && echo yes || echo no)"

# 5. Nothing new: one exec (the tips), no bundle.
before="$(execs b1)"
out="$(within 120 mirror_feed b1 acme/app 2>&1)"
t current-feed-says "mirror: b1: acme/app current" "$out"
t current-feed-one-exec 1 "$(( $(execs b1) - before ))"

# 6. A push, a delete and a force push upstream: only the delta goes.
commit d.txt three
git -C "$W" push -q "$GH/acme/app.git" main
git -C "$W" push -q "$GH/acme/app.git" :feat
git -C "$W" checkout -qb force main~1
commit e.txt rewritten
git -C "$W" push -q -f "$GH/acme/app.git" force:refs/pull/7/head
git -C "$W" checkout -q main
within 120 mirror_sync acme/app 2>/dev/null
out="$(within 120 mirror_feed b1 acme/app 2>&1)"
bytes="$(sed -n 's/.*fed (\([0-9]*\) bytes).*/\1/p' <<<"$out")"
seed_bytes="$(stat -c %s "$COPY.seed/bundle")"
t delta-fed yes "$([ -n "$bytes" ] && echo yes || echo "no: $out")"
t delta-smaller-than-seed yes "$([ "${bytes:-999999}" -lt "$seed_bytes" ] && echo yes || echo "no: $bytes >= $seed_bytes")"
t delta-refs-equal "$(refs_of "$COPY")" "$(refs_of "$(replica b1 acme/app)")"
t delta-deleted-branch-gone absent "$(git -C "$(replica b1 acme/app)" rev-parse -q --verify refs/heads/feat >/dev/null && echo present || echo absent)"
t delta-force-pushed "$(git -C "$W" rev-parse force)" "$(git -C "$(replica b1 acme/app)" rev-parse refs/pull/7/head)"

# 7. A replica the agent changed is set back by the next feed.
git -C "$(replica b1 acme/app)" update-ref refs/heads/main "$(git -C "$W" rev-parse main~2)"
git -C "$(replica b1 acme/app)" update-ref refs/heads/planted "$(git -C "$W" rev-parse main)"
within 120 mirror_feed b1 acme/app >/dev/null 2>&1
t tampered-replica-set-back "$(refs_of "$COPY")" "$(refs_of "$(replica b1 acme/app)")"

# 8. The receiver's refusals: nothing moves.
recv() { HOME="$STUB_BOXES/b1" DUTY_DIR="$STUB_BOXES/b1/duty" "$SHARED/bin/crew-mirror-recv.sh" "$@"; }
snap="$(refs_of "$(replica b1 acme/app)")"
main_sha="$(git -C "$COPY" rev-parse main)"
t recv-bad-header 2 "$(printf 'HELLO\n' | recv acme/app >/dev/null 2>&1; echo $?)"
t recv-bad-repo 2 "$(printf 'CREW-MIRROR 1 0 0 -\n' | recv ../../etc >/dev/null 2>&1; echo $?)"
t recv-ref-outside-namespaces 2 "$(printf 'CREW-MIRROR 1 1 0 refs/heads/main\n%s refs/remotes/x\n' "$main_sha" | recv acme/app >/dev/null 2>&1; echo $?)"
t recv-short-manifest 2 "$(printf 'CREW-MIRROR 1 2 0 refs/heads/main\n%s refs/heads/main\n' "$main_sha" | recv acme/app >/dev/null 2>&1; echo $?)"
t recv-missing-object 3 "$(printf 'CREW-MIRROR 1 1 0 refs/heads/main\n%s refs/heads/main\n' "$(printf '%040d' 1 | tr 0 a)" | recv acme/app >/dev/null 2>&1; echo $?)"
t recv-refusals-moved-nothing "$snap" "$(refs_of "$(replica b1 acme/app)")"
t recv-tips-none-without-replica "" "$(HOME="$TMP/nobody" DUTY_DIR="$TMP/nobody/duty" "$SHARED/bin/crew-mirror-recv.sh" --tips acme/app)"

# 9. The box's checkout: from the replica, fetching it, pushing to GitHub.
BOXHOME="$STUB_BOXES/b1"
(
  export HOME="$BOXHOME" DUTY_DIR="$BOXHOME/duty"
  # shellcheck source=shared/lib/common.sh
  source "$SHARED/lib/common.sh"
  gh() { echo "gh $*" >>"$TMP/gh.calls"; return 1; }
  warn() { echo "WARN $*" >>"$TMP/checkout.log"; }
  log() { echo "LOG $*" >>"$TMP/checkout.log"; }
  ME=bot
  HOST_MIRROR=1
  dir="$DUTY_DIR/work/app"
  ensure_checkout acme/app "$dir"; echo "rc=$?"
  echo "url=$(git -C "$dir" config --get remote.origin.url)"
  echo "push=$(git -C "$dir" remote get-url --push origin)"
  echo "fetch=$(git -C "$dir" remote get-url origin)"
  echo "head=$(git -C "$dir" rev-parse HEAD)"
  echo "pr=$(git -C "$dir" rev-parse -q --verify refs/remotes/origin/pr/7 || echo none)"
  # shellcheck source=shared/lib/duty-review.sh
  source "$SHARED/lib/duty-review.sh"
  echo "review-repo=$(_review_remote_repo "$dir" || echo none)"
  # A fork remote is never read by fetch --all while the copy is the source.
  git -C "$dir" remote add fork "https://github.com/bot/app.git"
  ensure_checkout acme/app "$dir"
  echo "forkskip=$(git -C "$dir" config --get remote.fork.skipFetchAll)"
  # Main moves upstream; after a feed, a plain fetch of origin sees it.
  printf 'FEED\n' >"$TMP/checkout.sync"
  while [ -e "$TMP/checkout.sync" ]; do sleep 0.1; done
  git -C "$dir" fetch -q origin
  echo "fetched=$(git -C "$dir" rev-parse origin/main)"
  # The switch off: put back on GitHub.
  HOST_MIRROR=""
  ensure_checkout acme/app "$dir" >/dev/null 2>&1
  echo "off-url=$(git -C "$dir" remote get-url origin)"
  echo "off-push=$(git -C "$dir" config --get remote.origin.pushurl || echo unset)"
  echo "off-refspecs=$(git -C "$dir" config --get-all remote.origin.fetch | paste -sd' ' -)"
  echo "off-pr=$(git -C "$dir" rev-parse -q --verify refs/remotes/origin/pr/7 || echo none)"
  echo "off-forkskip=$(git -C "$dir" config --get remote.fork.skipFetchAll || echo unset)"
  # A box with no replica yet, switch on: no clone, no GitHub read.
  HOST_MIRROR=1
  rm -f "$TMP/gh.calls"
  ensure_checkout other/secret "$DUTY_DIR/work/secret"; echo "unfed-rc=$?"
  echo "unfed-dir=$([ -e "$DUTY_DIR/work/secret" ] && echo made || echo none)"
  echo "unfed-gh=$(if [ -f "$TMP/gh.calls" ]; then wc -l <"$TMP/gh.calls"; else echo 0; fi)"
) >"$TMP/checkout.out" 2>&1 &
co_pid=$!
while [ ! -e "$TMP/checkout.sync" ] && kill -0 "$co_pid" 2>/dev/null; do sleep 0.1; done
commit f.txt four
git -C "$W" push -q "$GH/acme/app.git" main
within 120 mirror_sync acme/app 2>/dev/null
within 120 mirror_feed b1 acme/app >/dev/null 2>&1
rm -f "$TMP/checkout.sync"
wait "$co_pid"
co() { sed -n "s/^$1=//p" "$TMP/checkout.out"; }
t checkout-cloned 0 "$(co rc)"
t checkout-origin-config-is-github "https://github.com/acme/app.git" "$(co url)"
t checkout-fetches-replica "$(replica b1 acme/app)" "$(co fetch)"
t checkout-pushes-github "https://github.com/acme/app" "$(co push)"
t checkout-at-copy-main "$(git -C "$COPY" rev-parse refs/heads/main~1)" "$(co head)"
t checkout-review-reads-repo acme/app "$(co review-repo)"
t checkout-pr-head-readable "$(git -C "$W" rev-parse force)" "$(co pr)"
t checkout-fork-skipped-by-fetch-all true "$(co forkskip)"
t checkout-fetch-sees-fed-main "$(git -C "$W" rev-parse main)" "$(co fetched)"
t checkout-off-origin-github "https://github.com/acme/app.git" "$(co off-url)"
t checkout-off-no-pushurl unset "$(co off-push)"
t checkout-off-no-pr-refspec "+refs/heads/*:refs/remotes/origin/*" "$(co off-refspecs)"
t checkout-off-pr-refs-gone none "$(co off-pr)"
t checkout-off-fork-fetched-again unset "$(co off-forkskip)"
t checkout-unfed-refuses 1 "$(co unfed-rc)"
t checkout-unfed-no-clone none "$(co unfed-dir)"
t checkout-unfed-no-github 0 "$(co unfed-gh)"
t checkout-unfed-said yes "$(grep -q 'waiting for the host' "$TMP/checkout.log" && echo yes || echo no)"

# 9b. Upkeep: the copy repacked by its own step (round 3: never by a sync
# or in a feed's path), the replica by its feed.
MIRROR_GC_S=0
rm -f "$COPY.gc"
within 120 mirror_sync acme/app 2>/dev/null
t r3-sync-does-not-repack absent "$([ -e "$COPY.gc" ] && echo present || echo absent)"
within 120 mirror_gc acme/app 2>/dev/null
t r3-gc-own-step present "$([ -e "$COPY.gc" ] && echo present || echo absent)"
t gc-copy-packed "count: 0 packs: 1" "$(git -C "$COPY" count-objects -v | awk '$1 == "count:" || $1 == "packs:"' | paste -sd' ' -)"
MIRROR_GC_S=86400
t gc-replica-packs-before yes "$(n="$(find "$(replica b1 acme/app)/objects/pack" -name '*.pack' | wc -l)"; [ "$n" -gt 1 ] && echo yes || echo "no: $n")"
commit g.txt five
git -C "$W" push -q "$GH/acme/app.git" main
within 120 mirror_sync acme/app 2>/dev/null
CREW_MIRROR_PACKS_MAX=1 within 120 mirror_feed b1 acme/app >/dev/null 2>&1
t gc-replica-repacked 1 "$(find "$(replica b1 acme/app)/objects/pack" -name '*.pack' | wc -l)"
t gc-replica-still-equal "$(refs_of "$COPY")" "$(refs_of "$(replica b1 acme/app)")"

# A feed holds the copy's lock SHARED from its refs through its last send:
# a fetch (exclusive) holds it off; another reader does not; and a fetch
# waits for a feed whose send is slow.
flock -x "$COPY.lock" sleep 2 &
holder=$!
sleep 0.3
start="$(date +%s%N)"
within 60 mirror_feed b1 acme/app >/dev/null 2>&1
t lock-feed-waits-for-fetch yes "$([ $(( ($(date +%s%N) - start) / 1000000 )) -ge 1200 ] && echo yes || echo no)"
wait "$holder"
flock -s "$COPY.lock" sleep 2 &
holder=$!
sleep 0.3
start="$(date +%s%N)"
within 60 mirror_feed b1 acme/app >/dev/null 2>&1
t lock-feeds-share yes "$([ $(( ($(date +%s%N) - start) / 1000000 )) -lt 1200 ] && echo yes || echo no)"
wait "$holder"
cat >"$STUB_BOXES/s1.recv" <<S1
#!/usr/bin/env bash
[ "\${1:-}" != --tips ] || exit 0
cat >/dev/null; sleep 2; exec "$SHARED/bin/crew-mirror-recv.sh" --tips acme/app >/dev/null
S1
chmod +x "$STUB_BOXES/s1.recv"
within 60 mirror_feed s1 acme/app >/dev/null 2>&1 &
feeder=$!
sleep 0.5
start="$(date +%s%N)"
( flock -x -w 30 9 && : ) 9>"$COPY.lock"
t r2-lock-held-through-send yes "$([ $(( ($(date +%s%N) - start) / 1000000 )) -ge 1000 ] && echo yes || echo no)"
wait "$feeder"
rm -f "$STUB_BOXES/s1.recv"; rm -rf "$COPY.seeds-sent/s1" "$COPY.sent/s1"

# Round 2: only plain tips lines reach the copy's git, and only so many.
sha="$(git -C "$COPY" rev-parse main)"
t r2-tips-keeps-plain "$sha refs/heads/main
HEAD refs/heads/main" "$(printf '%s refs/heads/main\nHEAD refs/heads/main\n' "$sha" | mirror_tips_clean)"
t r2-tips-drops-revisions "" "$(printf ':/one refs/heads/x\nmain~3 refs/heads/y\n%s@{1} refs/heads/z\n%s refs/remotes/x\n%s refs/heads/a b\nHEAD main\n' "$sha" "$sha" "$sha" | mirror_tips_clean)"
t r2-tips-sha256 "$(printf '%064d' 0) refs/tags/v" "$(printf '%064d refs/tags/v\n' 0 | mirror_tips_clean)"
t r2-tips-line-cap 1 "$(MIRROR_TIPS_LINES=5; seq 1 6 | sed "s/.*/$sha refs\/heads\/b&/" | mirror_tips_clean >/dev/null 2>&1; echo $?)"
cat >"$STUB_BOXES/r1.recv" <<R1
#!/usr/bin/env bash
if [ "\${1:-}" = --tips ]; then
  echo "$(git -C "$COPY" rev-parse main~1) refs/heads/main"
  for i in \$(seq 1 20); do echo ":/zz\$i refs/heads/x\$i"; done
  exit 0
fi
cat >/dev/null
R1
chmod +x "$STUB_BOXES/r1.recv"
mkdir -p "$TMP/gitlog"
cat >"$TMP/gitlog/git" <<GW
#!/usr/bin/env bash
[ "\${3:-}" != cat-file ] || tee -a "$TMP/gitlog/cat-file.in" | exec "$(command -v git)" "\$@"
[ "\${3:-}" = cat-file ] || exec "$(command -v git)" "\$@"
GW
chmod +x "$TMP/gitlog/git"
: >"$TMP/gitlog/cat-file.in"
# shellcheck disable=SC2031 # this PATH is meant for the one feed
PATH="$TMP/gitlog:$PATH" within 60 mirror_feed r1 acme/app >/dev/null 2>&1
t r2-regex-feed-read-the-tips yes "$([ -s "$TMP/gitlog/cat-file.in" ] && echo yes || echo no)"
t r2-regex-tips-never-reach-git 0 "$(awk '/:\// {n++} END {print n + 0}' "$TMP/gitlog/cat-file.in")"
MIRROR_TIPS_LINES=10
out="$(within 60 mirror_feed r1 acme/app 2>&1)"; rc=$?
t r2-too-many-tips-refused 1 "$rc"
t r2-too-many-tips-said yes "$(grep -q 'more than 10; not read' <<<"$out" && echo yes || echo "no: $out")"
MIRROR_TIPS_LINES=10000
rm -f "$STUB_BOXES/r1.recv"; rm -rf "$COPY.backoff/r1" "$COPY.seeds-sent/r1"

# Round 2: a box that always says it has nothing is never sent the whole
# repository a tick. Round 4: after the one seed it accepted, its "nothing"
# again is the refs it had before that feed — a failure and a wait, not a
# second seed.
cat >"$STUB_BOXES/e1.recv" <<E1
#!/usr/bin/env bash
[ "\${1:-}" = --tips ] && exit 0
n=\$(cat | wc -c); echo "\$n" >>"$STUB_BOXES/e1.got"; exit 0
E1
chmod +x "$STUB_BOXES/e1.recv"
for i in 1 2 3; do
  within 60 mirror_feed e1 acme/app >"$TMP/e1.$i" 2>&1
  [ "$i" -ne 1 ] || e1_first="$(wc -l <"$STUB_BOXES/e1.got")"
done
t r2-empty-box-seeds-once 1 "$(wc -l <"$COPY.seeds-sent/e1")"
t r2-empty-box-nothing-after-the-first-feed "$e1_first" "$(wc -l <"$STUB_BOXES/e1.got")"
t r4-empty-box-same-tips-said yes "$(grep -q 'e1: its replica of acme/app reports the refs it had before the last feed it accepted' "$TMP/e1.2" && echo yes || echo "no: $(cat "$TMP/e1.2")")"
t r2-empty-box-backs-off yes "$([ "$(mirror_backoff_left "$COPY" e1)" -gt 0 ] && echo yes || echo no)"
rm -f "$STUB_BOXES/e1.recv"

# Round 2: a new seed replaces bundle and refs together.
old="$(readlink -f "$COPY.seed")"
MIRROR_SEED_MAX_S=0 mirror_seed acme/app "$COPY"
new="$(readlink -f "$COPY.seed")"
t r2-seed-swapped-whole yes "$([ "$old" != "$new" ] && [ -s "$new/bundle" ] && [ -s "$new/refs" ] && echo yes || echo no)"
t r2-seed-old-dir-gone absent "$([ -e "$old" ] && echo present || echo absent)"
t r2-seed-refs-match-bundle yes "$(git bundle list-heads "$new/bundle" | awk '$2 ~ /^refs\//' | sort | cmp -s - <(awk '$1 != "HEAD"' "$new/refs" | sort) && echo yes || echo no)"

# 9c. A hostile box (#1027 review, finding 6): one that hangs, one that
# prints without end, one that always says objects are missing. Each costs
# the host a deadline at most, and the last no fresh bundle and no retry
# until its wait is over.
printf '#!/usr/bin/env bash\nexec sleep 317\n' >"$STUB_BOXES/h1.recv"
printf '#!/usr/bin/env bash\nexec yes tips\n' >"$STUB_BOXES/h2.recv"
cat >"$STUB_BOXES/h3.recv" <<H3
#!/usr/bin/env bash
cat >"\$HOME/got.\$(date +%s%N)"
[ "\${1:-}" != --tips ] || { echo "$(git -C "$COPY" rev-parse main~2) refs/heads/main"; exit 0; }
exit 3
H3
chmod +x "$STUB_BOXES"/h?.recv
MIRROR_EXEC_S=2 MIRROR_TIPS_S=2
start="$(date +%s)"
out="$(within 120 mirror_feed h1 acme/app 2>&1)"; rc=$?
t hostile-hang-fails 1 "$rc"
t hostile-hang-bounded yes "$([ $(( $(date +%s) - start )) -lt 15 ] && echo yes || echo no)"
t hostile-hang-said yes "$(grep -q 'did not answer within 2s' <<<"$out" && echo yes || echo "no: $out")"
# shellcheck disable=SC2009 # one exact command line, never a pattern that matches itself
t hostile-hang-left-nothing 0 "$(ps -eo args | grep -cx 'sleep 317')"
start="$(date +%s)"
out="$(within 120 mirror_feed h2 acme/app 2>&1)"; rc=$?
t hostile-endless-fails 1 "$rc"
t hostile-endless-bounded yes "$([ $(( $(date +%s) - start )) -lt 15 ] && echo yes || echo no)"
t hostile-endless-said yes "$(grep -q 'printed more than' <<<"$out" && echo yes || echo "no: $out")"
seed_at="$(stat -c %Y "$COPY.seed/bundle")"
: >"$STUB_BOXES/exec.log"
out="$(within 120 mirror_feed h3 acme/app 2>&1)"; rc=$?
t hostile-exit3-fails 1 "$rc"
t hostile-exit3-tips-delta-seed 3 "$(execs h3)"
t hostile-exit3-seed-not-rebuilt "$seed_at" "$(stat -c %Y "$COPY.seed/bundle")"
last="$(find "$STUB_BOXES/h3" -maxdepth 1 -name 'got.*' | sort | tail -n1)"
t hostile-exit3-sent-the-cached-seed same "$(tail -c "$(stat -c %s "$COPY.seed/bundle")" "$last" | cmp -s - "$COPY.seed/bundle" && echo same || echo differs)"
out="$(within 120 mirror_feed h3 acme/app 2>&1)"; rc=$?
t hostile-backoff-skips 3 "$(execs h3)"
t hostile-backoff-said yes "$(grep -q 'waits [0-9]*s more' <<<"$out" && echo yes || echo "no: $out")"
read -r _ wait <"$COPY.backoff/h3"
t hostile-backoff-first "$MIRROR_BACKOFF_S" "$wait"
printf '1 %s\n' "$wait" >"$COPY.backoff/h3"
within 120 mirror_feed h3 acme/app >/dev/null 2>&1
read -r _ wait <"$COPY.backoff/h3"
t hostile-backoff-doubles "$((MIRROR_BACKOFF_S * 2))" "$wait"
MIRROR_EXEC_S=300 MIRROR_TIPS_S=30
rm -f "$STUB_BOXES"/h?.recv


# --- Round 3 (#1027 review at 1913ce4) -----------------------------------------
# A seed as the copy stands, so a seeded box needs no delta after it.
MIRROR_SEED_MAX_S=0 mirror_seed acme/app "$COPY"
# F7: no login shell for the mirror's execs either.
: >"$STUB_BOXES/exec.log"
within 60 mirror_feed b1 acme/app >/dev/null 2>&1
t r3-exec-no-login-shell 0 "$(grep -c -- ' -lc ' "$STUB_BOXES/exec.log")"
t r3-exec-noprofile-norc yes "$(grep -q -- 'bash --noprofile --norc -c' "$STUB_BOXES/exec.log" && echo yes || echo no)"

# F3: a box that names a tip the copy never held (a made-up replica) is a
# seed request — the cached seed, counted, capped — never a whole-repository
# delta every tick.
seed_size() { stat -c %s "$(readlink -f "$COPY.seed")/bundle"; }
fake_recv() { # BOX TIP… — a box that claims each TIP in turn and takes every feed (rc 0)
  local b="$1"; shift
  printf '%s\n' "$@" >"$STUB_BOXES/$b.tips"
  cat >"$STUB_BOXES/$b.recv" <<R
#!/usr/bin/env bash
if [ "\$1" = --tips ]; then
  i=\$(cat "$STUB_BOXES/$b.i" 2>/dev/null || echo 0); echo \$((i + 1)) >"$STUB_BOXES/$b.i"
  n=\$(grep -c . "$STUB_BOXES/$b.tips")
  echo "\$(sed -n "\$((i % n + 1))p" "$STUB_BOXES/$b.tips") refs/heads/old"; exit 0
fi
n=\$(wc -c); echo "\$n" >>"$STUB_BOXES/$b.bytes"; exit 0
R
  chmod +x "$STUB_BOXES/$b.recv"
}
# (A new made-up tip each time: the same one again is round 4's same-tips rule.)
fake_recv f1 0123456789abcdef0123456789abcdef01234567 1123456789abcdef0123456789abcdef01234567 \
  2123456789abcdef0123456789abcdef01234567 3123456789abcdef0123456789abcdef01234567
for i in 1 2 3 4; do within 60 mirror_feed f1 acme/app >"$TMP/f1.$i" 2>&1; rm -f "$COPY.backoff/f1"; done
t r3-f3-fake-tip-seeds-counted 2 "$(wc -l <"$COPY.seeds-sent/f1" 2>/dev/null || echo 0)"
t r3-f3-fake-tip-capped yes "$(grep -q 'WARNING f1: asked for a whole seed' "$TMP/f1.3" && echo yes || echo "no: $(cat "$TMP/f1.3")")"
t r3-f3-fake-tip-said-why yes "$(grep -q 'the copy knows none of its tips' "$TMP/f1.3" && echo yes || echo no)"
t r3-f3-fake-tip-two-sends 2 "$(wc -l <"$STUB_BOXES/f1.bytes")"
t r3-f3-fake-tip-at-most-seed-sized yes "$(awk -v max="$(( $(seed_size) + 4096 ))" '$1 > max {bad=1} END {print bad ? "no" : "yes"}' "$STUB_BOXES/f1.bytes")"
# A stale replica (it names the root commit, which the copy holds) whose
# delta is nearly the whole repository: the cached seed instead, counted.
root="$(git -C "$COPY" rev-list --max-parents=0 main | head -1)"
fake_recv f2 "$root" "$(git -C "$COPY" rev-list --reverse main | sed -n 2p)"
for i in 1 2 3 4; do MIRROR_DELTA_SEED_MIN=0 within 60 mirror_feed f2 acme/app >"$TMP/f2.$i" 2>&1; rm -f "$COPY.backoff/f2"; done
t r3-f3-stale-seeds-counted 2 "$(wc -l <"$COPY.seeds-sent/f2" 2>/dev/null || echo 0)"
# Round 8 (F1b): past its cap, a root tip is refused before anything is built.
t r3-f3-stale-capped yes "$(grep -q 'WARNING f2: its tips of acme/app are far behind the copy, a seed asked for past its 2 in 6h; nothing built' "$TMP/f2.3" && echo yes || echo "no: $(cat "$TMP/f2.3")")"
t r3-f3-stale-at-most-seed-sized yes "$(awk -v max="$(( $(seed_size) + 4096 ))" '$1 > max {bad=1} END {print bad ? "no" : "yes"}' "$STUB_BOXES/f2.bytes")"
# ...while a small delta past a known tip stays a delta.
fake_recv f3 "$(git -C "$COPY" rev-parse main~1)"
within 60 mirror_feed f3 acme/app >/dev/null 2>&1
t r3-f3-known-tip-is-a-delta absent "$([ -e "$COPY.seeds-sent/f3" ] && echo present || echo absent)"

# F4: a seed counts once the box took it: a box not ready twice is fed on
# the third try, not locked out.
cat >"$STUB_BOXES/l1.recv" <<R
#!/usr/bin/env bash
if [ "\$1" != --tips ]; then
  n=\$(cat "$STUB_BOXES/l1.fails" 2>/dev/null || echo 0)
  if [ "\$n" -lt 2 ]; then echo \$((n+1)) >"$STUB_BOXES/l1.fails"; cat >/dev/null; echo "disk not ready" >&2; exit 1; fi
fi
exec "$SHARED/bin/crew-mirror-recv.sh" "\$@"
R
chmod +x "$STUB_BOXES/l1.recv"
for i in 1 2 3; do within 60 mirror_feed l1 acme/app >"$TMP/l1.$i" 2>&1; echo "rc=$?" >>"$TMP/l1.$i"; rm -f "$COPY.backoff/l1"; done
t r3-f4-not-ready-not-counted 1 "$(wc -l <"$COPY.seeds-sent/l1" 2>/dev/null || echo 0)"
t r3-f4-third-try-fed "$(refs_of "$COPY")" "$(refs_of "$(replica l1 acme/app)")"
t r3-f4-unfed-counted-then-cleared absent "$([ -e "$COPY.unfed/l1" ] && echo present || echo absent)"
# --force: past the cap and the wait.
_mirror_backoff_set "$COPY" f1
t r3-f4-capped-box-refused 1 "$(within 60 mirror_feed f1 acme/app >/dev/null 2>&1; echo $?)"
# The unfed count: failed feeds in a row; a feed that lands clears it.
n=0; read -r n _ <"$COPY.unfed/f1"
t r3-f4-unfed-counts-failures yes "$([ "$n" -ge 1 ] && echo yes || echo "no: $n")"
before="$(wc -l <"$STUB_BOXES/f1.bytes")"
MIRROR_FORCE=1 within 60 mirror_feed f1 acme/app >"$TMP/f1.force" 2>&1
t r3-f4-force-sends-the-seed 1 "$(( $(wc -l <"$STUB_BOXES/f1.bytes") - before ))"
t r3-f4-fed-clears-unfed absent "$([ -e "$COPY.unfed/f1" ] && echo present || echo absent)"
# ...and the sentinel's finding from it.
printf '6 %s\n' "$(date +%s)" >"$COPY.unfed/f1"
find_out="$(cd "$ROOT/fleet-floor/server" && python3 -c '
import json, sys
from floor import sentinel
f = sentinel.detect({"fleet-a": sys.argv[2]}, sys.argv[1], {})
print(json.dumps([v for v in f.values() if v["kind"] == "mirror-unfed"]))' "$HOST_STATE_DIR" "$CONFIG_DIR")"
t r3-f4-unfed-is-needs-you yes "$(jq -e '.[0].subject == "f1/acme/app" and .[0].needs_human and .[0].fleet == "fleet-a"' <<<"$find_out" >/dev/null && echo yes || echo "no: $find_out")"
printf '5 %s\n' "$(date +%s)" >"$COPY.unfed/f1"
find_out="$(cd "$ROOT/fleet-floor/server" && python3 -c '
import json, sys
from floor import mirror
print(len(mirror.findings(sys.argv[1], {"fleet-a": "x"})))' "$HOST_STATE_DIR")"
t r3-f4-unfed-below-tries-quiet 0 "$find_out"
# box rm / hire: the box's counts start over.
mirror_box_reset f1
t r3-f4-reset-clears absent "$([ -e "$COPY.seeds-sent/f1" ] || [ -e "$COPY.backoff/f1" ] || [ -e "$COPY.unfed/f1" ] && echo present || echo absent)"
t r3-f4-reset-keeps-others present "$([ -e "$COPY.seeds-sent/f2" ] && echo present || echo absent)"
# A seed's send has a deadline of its own, past a delta's.
cat >"$STUB_BOXES/d1.recv" <<R
#!/usr/bin/env bash
[ "\$1" = --tips ] && exit 0
sleep 3; exec "$SHARED/bin/crew-mirror-recv.sh" "\$@"
R
chmod +x "$STUB_BOXES/d1.recv"
out="$(MIRROR_EXEC_S=2 MIRROR_SEED_EXEC_S=20 within 60 mirror_feed d1 acme/app 2>&1)"
t r3-f4-seed-deadline-own "$(refs_of "$COPY")" "$(refs_of "$(replica d1 acme/app)")"
rm -f "$STUB_BOXES"/[fld]?.recv

# F5: the tips call has a short deadline; a slow answer is a soft failure;
# a box's tick has a budget.
cat >"$STUB_BOXES/w1.recv" <<R
#!/usr/bin/env bash
[ "\$1" != --tips ] || sleep "\$(cat "$STUB_BOXES/w1.sleep")"
exec "$SHARED/bin/crew-mirror-recv.sh" "\$@"
R
chmod +x "$STUB_BOXES/w1.recv"
echo 30 >"$STUB_BOXES/w1.sleep"
start="$(date +%s)"
out="$(MIRROR_TIPS_S=2 within 60 mirror_feed w1 acme/app 2>&1)"; rc=$?
t r3-f5-tips-deadline-fails 1 "$rc"
t r3-f5-tips-deadline-bounded yes "$([ $(( $(date +%s) - start )) -lt 15 ] && echo yes || echo "no: $(( $(date +%s) - start ))s")"
t r3-f5-tips-deadline-said yes "$(grep -q 'did not answer within 2s' <<<"$out" && echo yes || echo "no: $out")"
rm -f "$COPY.backoff/w1"
echo 3 >"$STUB_BOXES/w1.sleep"
out="$(MIRROR_TIPS_S=5 within 60 mirror_feed w1 acme/app 2>&1)"; rc=$?
t r3-f5-slow-still-fed 0 "$rc"
t r3-f5-slow-said yes "$(grep -q 'answered slowly' <<<"$out" && echo yes || echo "no: $out")"
# Round 7: slow is no wait of its own; its time is counted (the time ledger).
t r7-5-slow-no-wait 0 "$(mirror_backoff_left "$COPY" w1)"
t r7-1-slow-time-counted yes "$(u="$(mirror_time_used w1)"; [ "$u" -ge 3 ] && echo yes || echo "no: ${u}s")"
rm -f "$COPY.backoff/w1"
echo 5 >"$STUB_BOXES/w1.sleep"
start="$(date +%s)"
out="$(MIRROR_BOX_BUDGET_S=1 within 60 mirror_feed_member w1 2>&1)"; rc=$?
t r3-f5-budget-fails 1 "$rc"
t r3-f5-budget-bounded yes "$([ $(( $(date +%s) - start )) -lt 4 ] && echo yes || echo "no: $(( $(date +%s) - start ))s")"
rm -f "$STUB_BOXES/w1.recv" "$COPY.backoff/w1"

# F7: the fetch has a deadline.
mkdir -p "$TMP/slowgit"
cat >"$TMP/slowgit/git" <<GW
#!/usr/bin/env bash
for a in "\$@"; do [ "\$a" != fetch ] || exec sleep 30; done
exec "$(command -v git)" "\$@"
GW
chmod +x "$TMP/slowgit/git"
start="$(date +%s)"
# shellcheck disable=SC2031 # this PATH is meant for the one sync
out="$(PATH="$TMP/slowgit:$PATH" MIRROR_FETCH_S=2 within 60 mirror_sync acme/app 2>&1)"; rc=$?
t r3-f7-fetch-deadline-fails 1 "$rc"
t r3-f7-fetch-deadline-bounded yes "$([ $(( $(date +%s) - start )) -lt 15 ] && echo yes || echo "no: $(( $(date +%s) - start ))s")"

# --- Round 4 (#1027 review at e5836a4): bytes are the budget -----------------
MIRROR_SEED_MAX_S=0 mirror_seed acme/app "$COPY"
seed_bytes="$(seed_size)"
# A box that reads a whole seed and then says no (rc 1), fed again and again
# (its wait lifted each time): its byte budget, 3 seeds a day, stops it after
# two sends, whatever it answered; the reason is the sentinel's.
refuse_recv() { # BOX — says it has nothing; reads all it is sent; exits 1
  cat >"$STUB_BOXES/$1.recv" <<R
#!/usr/bin/env bash
[ "\$1" = --tips ] && exit 0
n=\$(wc -c); echo "\$n" >>"$STUB_BOXES/$1.bytes"; exit 1
R
  chmod +x "$STUB_BOXES/$1.recv"
}
refuse_recv q1
for i in 1 2 3 4 5 6; do MIRROR_BYTES_MIN=0 within 60 mirror_feed q1 acme/app >"$TMP/q1.$i" 2>&1; rm -f "$COPY.backoff/q1"; done
t r4-1-refused-seeds-not-taken absent "$([ -e "$COPY.seeds-sent/q1" ] && echo present || echo absent)"
t r4-1-byte-budget-two-sends 2 "$(wc -l <"$STUB_BOXES/q1.bytes")"
t r4-1-byte-budget-said yes "$(grep -q 'WARNING q1: .* more bytes would pass what it may be sent of this copy' "$TMP/q1.3" && echo yes || echo "no: $(cat "$TMP/q1.3")")"
t r4-1-byte-ledger-counts-refused yes "$(awk -v min="$((2 * seed_bytes))" '{ s += $2 } END { print (s >= min) ? "yes" : "no: " s }' "$COPY.bytes/q1")"
find_out="$(cd "$ROOT/fleet-floor/server" && python3 -c '
import json, sys
from floor import mirror
print(json.dumps([f for f in mirror.findings(sys.argv[1], {"fleet-a": "x"}) if f["subject"] == "q1/acme/app"]))' "$HOST_STATE_DIR")"
t r4-1-over-budget-is-needs-you yes "$(jq -e 'length == 1 and .[0].kind == "mirror-unfed" and .[0].human and .[0].evidence.reason == "bytes"' <<<"$find_out" >/dev/null && echo yes || echo "no: $find_out")"
MIRROR_BYTES_MIN=0 MIRROR_FORCE=1 within 60 mirror_feed q1 acme/app >"$TMP/q1.force" 2>&1
t r4-1-force-starts-the-count-over 3 "$(wc -l <"$STUB_BOXES/q1.bytes")"
t r4-1-force-clears-the-reason absent "$([ -e "$COPY.overbudget/q1" ] && echo present || echo absent)"
# Three such boxes in one pass: one seed is sent, counted when sent though
# refused; the others are put off.
cp "$CONFIG_DIR/fleet.roster" "$TMP/roster.saved"
printf 'q2 claude builder\nq3 claude builder\nq4 claude builder\n' >"$CONFIG_DIR/fleet.roster"
for b in q2 q3 q4; do refuse_recv "$b"; done
rm -f "$HOST_STATE_DIR/mirrors/fleet-a/pass.next"
MIRROR_FED=()
within 120 mirror_pass 0 >"$TMP/pass.out" 2>&1
t r4-1-one-seed-a-pass-though-refused 1 "$(cat "$STUB_BOXES"/q[234].bytes 2>/dev/null | wc -l)"
t r4-1-others-put-off 2 "$(grep -c 'its seed of acme/app waits for the next tick' "$TMP/pass.out")"
mv "$TMP/roster.saved" "$CONFIG_DIR/fleet.roster"
rm -f "$HOST_STATE_DIR/mirrors/fleet-a/pass.next"
# A seed's send has a hard ceiling, whatever its size says.
cat >"$STUB_BOXES/c1.recv" <<R
#!/usr/bin/env bash
[ "\$1" = --tips ] && exit 0
exec sleep 60
R
chmod +x "$STUB_BOXES/c1.recv"
start="$(date +%s)"
out="$(MIRROR_SEED_RATE=1 MIRROR_SEED_CEIL_S=3 within 60 mirror_feed c1 acme/app 2>&1)"; rc=$?
t r4-1-seed-ceiling-fails 1 "$rc"
t r4-1-seed-ceiling-bounded yes "$([ $(( $(date +%s) - start )) -lt 15 ] && echo yes || echo "no: $(( $(date +%s) - start ))s")"
# ...and starts only when it fits in the time the pass has left: put off,
# never started, never the box's failure.
rm -f "$COPY.backoff/c1" "$COPY.unfed/c1"
: >"$STUB_BOXES/exec.log"
out="$(MIRROR_PASS_DEADLINE_AT=$((SECONDS + 2)) MIRROR_SEED_EXEC_S=30 within 60 mirror_feed c1 acme/app 2>&1)"; rc=$?
t r4-1-seed-not-fitting-put-off "$MIRROR_DEFER" "$rc"
t r4-1-seed-not-fitting-said yes "$(grep -q 'c1: its seed of acme/app .* does not fit in the' <<<"$out" && echo yes || echo "no: $out")"
t r4-1-seed-not-fitting-not-started 1 "$(execs c1)"
t r4-1-seed-not-fitting-not-unfed absent "$([ -e "$COPY.unfed/c1" ] || [ -e "$COPY.backoff/c1" ] && echo present || echo absent)"

# R4-2: a box that names a known commit far back, takes the delta, and names
# the same commit again is not sent that delta every tick: the second time is
# a failure and a wait.
fake_recv g1 "$(git -C "$COPY" rev-list --reverse main | sed -n 2p)"
: >"$STUB_BOXES/exec.log"
for i in 1 2 3; do MIRROR_DELTA_SEED_PCT=100 within 60 mirror_feed g1 acme/app >"$TMP/g1.$i" 2>&1; rm -f "$COPY.backoff/g1"; done
t r4-2-old-tips-one-delta 1 "$(wc -l <"$STUB_BOXES/g1.bytes")"
t r4-2-old-tips-said yes "$(grep -q 'g1: its replica of acme/app reports the refs it had before the last feed it accepted' "$TMP/g1.2" && echo yes || echo "no: $(cat "$TMP/g1.2")")"
t r4-2-old-tips-unfed 2 "$(awk '{print $1}' "$COPY.unfed/g1" 2>/dev/null)"
MIRROR_FORCE=1 within 60 mirror_feed g1 acme/app >/dev/null 2>&1
t r4-2-force-feeds-again 2 "$(wc -l <"$STUB_BOXES/g1.bytes")"
rm -f "$STUB_BOXES"/[qcg]?.recv

# R4-3: the repack waits for a pass with time to spare; a feed that meets the
# copy held (a fetch, the repack) is put off, not counted against the box.
MIRROR_FED=()
rm -f "$COPY.gc"
MIRROR_GC_S=0 MIRROR_GC_MIN_S=100000 within 120 mirror_pass 0 >"$TMP/pass.out" 2>&1
t r4-3-repack-put-off yes "$(grep -q 'acme/app: its repack waits for a pass with 100000s to spare' "$TMP/pass.out" && echo yes || echo "no: $(cat "$TMP/pass.out")")"
t r4-3-repack-not-run absent "$([ -e "$COPY.gc" ] && echo present || echo absent)"
flock "$COPY.lock" sleep 8 &
holder=$!
for _ in $(seq 1 50); do flock -n -s "$COPY.lock" true 2>/dev/null || break; done
rm -f "$COPY.unfed/b1" "$COPY.backoff/b1"
out="$(MIRROR_FRESH_S=100000 MIRROR_LOCK_WAIT_S=1 within 60 mirror_feed b1 acme/app 2>&1)"; rc=$?
kill "$holder" 2>/dev/null; wait "$holder" 2>/dev/null
t r4-3-held-copy-put-off "$MIRROR_DEFER" "$rc"
t r4-3-held-copy-not-unfed absent "$([ -e "$COPY.unfed/b1" ] || [ -e "$COPY.backoff/b1" ] && echo present || echo absent)"

# R4-4: slow is judged against the exec's own deadline, not one the box's
# budget cut; an exec the budget ran out on is put off, not failed.
cat >"$STUB_BOXES/w2.recv" <<R
#!/usr/bin/env bash
[ "\$1" != --tips ] || sleep "\$(cat "$STUB_BOXES/w2.sleep")"
exec "$SHARED/bin/crew-mirror-recv.sh" "\$@"
R
chmod +x "$STUB_BOXES/w2.recv"
echo 0 >"$STUB_BOXES/w2.sleep"
within 60 mirror_feed w2 acme/app >/dev/null 2>&1
echo 3 >"$STUB_BOXES/w2.sleep"
MIRROR_FED=()
out="$(MIRROR_BOX_BUDGET_S=5 MIRROR_TIPS_S=30 within 60 mirror_feed_member w2 2>&1)"; rc=$?
t r4-4-not-slow-against-own-deadline 0 "$rc"
t r4-4-no-wait yes "$([ "$(mirror_backoff_left "$COPY" w2)" -eq 0 ] && echo yes || echo "no: $out")"
rm -f "$STUB_BOXES/w2.recv"

# Round 5: put off only when the box's earlier execs this tick used its
# budget up. Round 7: counted in its own execs' time. Its tips take 2 s of a
# 6 s budget, so its send has 3 s left of the 30 s it would have had: that is
# cut, runs out and is put off — no unfed count, no wait — and the 2 + 3 s
# are in its time ledger.
prev="$(git -C "$COPY" rev-parse main~1)"
BOXES_DIR="$HOST_STATE_DIR/mirrors/fleet-a/boxes"
cat >"$STUB_BOXES/w3.recv" <<R
#!/usr/bin/env bash
if [ "\$1" = --tips ]; then sleep 2; echo "$prev refs/heads/main"; exit 0; fi
cat >/dev/null; sleep 60
R
chmod +x "$STUB_BOXES/w3.recv"
MIRROR_FED=()
MIRROR_BOX_BUDGET_S=6 MIRROR_SEND_S=30 MIRROR_EXEC_S=30 within 60 mirror_feed_member w3 >"$TMP/w3.1" 2>&1
t r4-4-budget-out-said yes "$(grep -q 'w3: its 6s for this tick ran out; the rest waits' "$TMP/w3.1" && echo yes || echo "no: $(cat "$TMP/w3.1")")"
t r4-4-budget-out-not-unfed absent "$([ -e "$COPY.unfed/w3" ] && echo present || echo absent)"
t r7-3-cut-no-wait 0 "$(mirror_backoff_left "$COPY" w3)"
t r7-1-cut-time-counted yes "$(u="$(mirror_time_used w3)"; [ "$u" -ge 5 ] && [ "$u" -le 7 ] && echo yes || echo "no: ${u}s")"
t r7-1-ledger-lock present "$([ -e "$BOXES_DIR/w3.time.lock" ] && echo present || echo absent)"
t r7-1-ledger-no-temp 0 "$(find "$BOXES_DIR" -name 'w3.time.??????' | wc -l)"
rm -f "$STUB_BOXES/w3.recv"

# Round 6 (4): a box's byte ledger is written under its lock — a writer
# waits for it and, past MIRROR_LEDGER_WAIT_S, puts the feed off, sending
# nothing. Round 7 (2): the wait is the host's, not the box's: never a
# failure, and not in its time.
fake_recv l4 "$prev"
mkdir -p "$COPY.bytes"
( exec 9>"$COPY.bytes/l4.lock"; flock 9; exec sleep 60 ) &  # the holder is the sleep: killed, the lock goes
holder=$!
for _ in $(seq 1 50); do flock -n "$COPY.bytes/l4.lock" true 2>/dev/null || break; done
for i in 1 2 3 4; do
  MIRROR_FED=()
  MIRROR_LEDGER_WAIT_S=1 within 60 mirror_feed_member l4 >"$TMP/l4.$i" 2>&1
done
kill "$holder" 2>/dev/null; wait "$holder" 2>/dev/null
t r6-4-ledger-held-said yes "$(grep -q 'l4: its byte count is held; fed later' "$TMP/l4.1" && echo yes || echo "no: $(cat "$TMP/l4.1")")"
t r6-4-ledger-held-nothing-sent absent "$([ -e "$STUB_BOXES/l4.bytes" ] && echo present || echo absent)"
t r6-4-ledger-held-put-off absent "$([ -e "$COPY.unfed/l4" ] || [ -e "$COPY.backoff/l4" ] && echo present || echo absent)"
t r7-2-ledger-wait-not-counted 0 "$(mirror_time_used l4)"
rm -f "$STUB_BOXES/l4.recv"
# The copy held by a fetch: the same.
fake_recv c7 "$prev"
( exec 9>"$COPY.lock"; flock 9; exec sleep 60 ) &  # the holder is the sleep: killed, the lock goes
holder=$!
for _ in $(seq 1 50); do flock -n "$COPY.lock" true 2>/dev/null || break; done
MIRROR_FED=()
MIRROR_LOCK_WAIT_S=3 within 60 mirror_feed_member c7 >"$TMP/c7.1" 2>&1
kill "$holder" 2>/dev/null; wait "$holder" 2>/dev/null
t r7-2-copy-held-said yes "$(grep -q 'the copy is held by a fetch or its repack; c7 is fed later' "$TMP/c7.1" && echo yes || echo "no: $(cat "$TMP/c7.1")")"
t r7-2-copy-held-put-off absent "$([ -e "$COPY.unfed/c7" ] || [ -e "$COPY.backoff/c7" ] && echo present || echo absent)"
t r7-2-copy-wait-not-counted 0 "$(mirror_time_used c7)"
rm -f "$STUB_BOXES/c7.recv"

# Round 7 (1, alt.sh and rot.sh): a box that stalls one repository's cut
# send, then is clean, then stalls the other: each tick's deferral costs it
# no wait, but its time does — past MIRROR_BOX_TIME_S in the window it is
# not fed at all until the window frees (or --force), and what it took is
# bounded by its time and one tick's budget.
app_main_before="$(git -C "$W" rev-parse main)"
git init -q --bare -b main "$GH/acme/lib.git"
git -C "$W" push -q "$GH/acme/lib.git" main
printf 'acme/lib\n' >>"$CONFIG_DIR/repos.txt"
LIB="$HOST_STATE_DIR/mirrors/fleet-a/acme/lib.git"
within 60 mirror_sync acme/lib >/dev/null 2>&1
MIRROR_FED=(); MIRROR_FORCE=1 within 60 mirror_feed_member x1 >/dev/null 2>&1
MIRROR_FED=(); MIRROR_FORCE=1 within 60 mirror_feed_member x1 >/dev/null 2>&1
t r6-1-two-repos-warm "$(refs_of "$LIB")" "$(refs_of "$(replica x1 acme/lib)")"
cat >"$STUB_BOXES/x1.recv" <<R
#!/usr/bin/env bash
repo="\${*: -1}"
if [ "\$1" = --tips ]; then sleep 1; exec "$SHARED/bin/crew-mirror-recv.sh" "\$@"; fi
if [ "\$repo" = "\$(cat "$STUB_BOXES/x1.bad" 2>/dev/null)" ]; then cat >/dev/null; sleep 60; fi
sleep 1; exec "$SHARED/bin/crew-mirror-recv.sh" "\$@"
R
chmod +x "$STUB_BOXES/x1.recv"
rm -f "$BOXES_DIR/x1.time" "$BOXES_DIR/x1.overtime"
x1_tick() { # N BAD — a push to both, then one tick of x1 with a 6 s budget, BAD's send stalling
  local r
  for r in app lib; do
    printf '%s\n' "$1$r" >"$W/x1.txt"; git -C "$W" add x1.txt; git -C "$W" commit -qm "x1 $1 $r"; git -C "$W" push -q "$GH/acme/$r.git" main
    mirror_sync "acme/$r" >/dev/null 2>&1
  done
  printf '%s\n' "$2" >"$STUB_BOXES/x1.bad"
  MIRROR_FED=()
  : >"$STUB_BOXES/exec.log"
  MIRROR_BOX_BUDGET_S=6 MIRROR_SEND_S=8 MIRROR_TIPS_S=8 MIRROR_BOX_TIME_S=14 within 60 mirror_feed_member x1 >"$TMP/x1.$1" 2>&1
}
x1_tick 1 acme/lib
t r7-1-alt-app-fed "$(refs_of "$COPY")" "$(refs_of "$(replica x1 acme/app)")"
t r7-1-alt-lib-cut yes "$(grep -q 'x1: its 6s for this tick ran out' "$TMP/x1.1" && echo yes || echo "no: $(cat "$TMP/x1.1")")"
t r7-1-alt-lib-no-wait 0 "$(mirror_backoff_left "$LIB" x1)"
x1_tick 2 none
t r7-1-alt-clean-fed "$(refs_of "$LIB")" "$(refs_of "$(replica x1 acme/lib)")"
x1_tick 3 acme/app
# Round 8 (F2): cut to what is left of its time in the window.
t r7-1-rot-app-cut yes "$(grep -q 'x1: its 14s for the last 60 min ran out' "$TMP/x1.3" && echo yes || echo "no: $(cat "$TMP/x1.3")")"
x1_used="$(mirror_time_used x1)"
x1_tick 4 none
t r7-1-over-said yes "$(grep -q 'x1: its execs took [0-9]*s of the last 60 min, all it may use (14)' "$TMP/x1.4" && echo yes || echo "no: $(cat "$TMP/x1.4")")"
t r7-1-over-not-fed 0 "$(execs x1)"
# Round 8 (F2): no exec runs past the cap (a seed's own deadline aside).
t r7-1-bounded yes "$([ "$x1_used" -ge 13 ] && [ "$x1_used" -le 14 ] && echo yes || echo "no: ${x1_used}s")"
t r7-1-overtime-counted 1 "$(awk '{print $1}' "$BOXES_DIR/x1.overtime" 2>/dev/null)"
# MIRROR_TIME_WINDOWS windows in a row is the sentinel's; a window since not
# over is stale.
x1_floor() {
  (cd "$ROOT/fleet-floor/server" && python3 -c '
import json, sys
from floor import mirror
print(json.dumps([f["evidence"].get("reason") for f in mirror.findings(sys.argv[1], {"fleet-a": "x"}) if f["subject"] == "x1"]))' "$HOST_STATE_DIR")
}
cp "$BOXES_DIR/x1.overtime" "$TMP/x1.overtime"
echo "3 $(date +%s) $(( $(date +%s) / 3600 ))" >"$BOXES_DIR/x1.overtime"
t r7-1-floor-time-finding '["time"]' "$(x1_floor)"
echo "3 $(date +%s) $(( $(date +%s) / 3600 - 2 ))" >"$BOXES_DIR/x1.overtime"
t r7-1-floor-stale-overtime '[]' "$(x1_floor)"
cp "$TMP/x1.overtime" "$BOXES_DIR/x1.overtime"
# --force starts its time over.
: >"$STUB_BOXES/exec.log"
MIRROR_FED=(); MIRROR_FORCE=1 MIRROR_BOX_TIME_S=14 within 60 mirror_feed_member x1 >"$TMP/x1.f" 2>&1
t r7-1-force-feeds "$(refs_of "$COPY")" "$(refs_of "$(replica x1 acme/app)")"
t r7-1-force-resets-time yes "$(u="$(mirror_time_used x1)"; [ "$u" -lt 14 ] && [ ! -e "$BOXES_DIR/x1.overtime" ] && echo yes || echo "no: ${u}s")"
rm -f "$STUB_BOXES/x1.recv" "$STUB_BOXES/x1.bad"
sed -i '/^acme\/lib$/d' "$CONFIG_DIR/repos.txt"
rm -rf "$LIB" "$LIB".*
# acme/app as it was before, for the tests after.
git -C "$W" checkout -q main && git -C "$W" reset -q --hard "$app_main_before"
git -C "$W" push -qf "$GH/acme/app.git" main
within 60 mirror_sync acme/app >/dev/null 2>&1

# Round 7 (M3): mirror_box_reset takes the box's time with it.
mkdir -p "$BOXES_DIR"
for f in rs.time rs.time.lock rs.overtime; do : >"$BOXES_DIR/$f"; done
mirror_box_reset rs >/dev/null 2>&1
t r7-1-reset-takes-time 0 "$(find "$BOXES_DIR" -name 'rs.*' | wc -l)"

# Round 7 (4): one turn a box a tick — a wake's turn, fed or not, is the pass's.
fake_recv t1 "$prev"
printf '#!/usr/bin/env bash\nexit 1\n' >"$STUB_BOXES/t2.recv"; chmod +x "$STUB_BOXES/t2.recv"
one_turn() { # BOX — its wake's turn, then the pass's; prints the pass's execs into it
  MIRROR_FED=()
  mirror_feed_member "$1" >/dev/null 2>&1
  : >"$STUB_BOXES/exec.log"
  mirror_pass 0 >/dev/null 2>&1
  execs "$1"
}
cp "$CONFIG_DIR/fleet.roster" "$TMP/roster.saved"
printf 't1 claude builder\n' >"$CONFIG_DIR/fleet.roster"
t r7-4-one-turn-a-tick 0 "$(within 60 one_turn t1)"
# Round 8 (M4): a wake that failed is the box's turn too.
printf 't2 claude builder\n' >"$CONFIG_DIR/fleet.roster"
t r8-m4-failed-wake-one-turn 0 "$(within 60 one_turn t2)"
t r8-m4-failed-wake-did-fail 1 "$(awk '{print $1}' "$COPY.unfed/t2" 2>/dev/null)"
mv "$TMP/roster.saved" "$CONFIG_DIR/fleet.roster"
rm -f "$STUB_BOXES/t1.recv" "$STUB_BOXES/t2.recv"

# Round 8 (M3): over-cap windows in a row count up, MIRROR_TIME_WINDOWS of
# them said as Needs you.
echo "$(date +%s) 999999" >"$BOXES_DIR/c3.time"
c3_w=$(( $(date +%s) / MIRROR_TIME_WINDOW_S ))
echo "1 100 $((c3_w - 1))" >"$BOXES_DIR/c3.overtime"
_mirror_time_over c3 >/dev/null 2>&1
t r8-m3-second-window 2 "$(awk '{print $1}' "$BOXES_DIR/c3.overtime")"
echo "2 100 $((c3_w - 1))" >"$BOXES_DIR/c3.overtime"
c3_out="$(_mirror_time_over c3 2>&1)"
t r8-m3-third-window "3 100 $c3_w" "$(cat "$BOXES_DIR/c3.overtime")"
t r8-m3-third-said yes "$(grep -q 'c3: over its time 3 windows in a row; Needs you' <<<"$c3_out" && echo yes || echo "no: $c3_out")"
_mirror_time_over c3 >/dev/null 2>&1
t r8-m3-same-window-once "3 100 $c3_w" "$(cat "$BOXES_DIR/c3.overtime")"
# (F4) A turn that feeds every repository ends it: the floor's finding goes.
rm -f "$BOXES_DIR/c3.time"
fake_recv c3 "$prev"
MIRROR_FED=(); within 60 mirror_feed_member c3 >/dev/null 2>&1
t r8-4-recovered-overtime-gone absent "$([ -e "$BOXES_DIR/c3.overtime" ] && echo present || echo absent)"
rm -f "$STUB_BOXES/c3.recv"

# Round 8 (F1, ancient.sh): past its seed cap, a box alternates main at the
# root (a seed asked for) with "current". The ask is refused before anything
# is built, and "current" undoes neither the wait nor the failed count; a
# feed that lands, or --force, does.
cat >"$STUB_BOXES/a1.recv" <<R
#!/usr/bin/env bash
if [ "\$1" = --tips ] && [ -e "$STUB_BOXES/a1.root" ]; then echo "$root refs/heads/main"; exit 0; fi
exec "$SHARED/bin/crew-mirror-recv.sh" "\$@"
R
chmod +x "$STUB_BOXES/a1.recv"
MIRROR_FORCE=1 within 60 mirror_feed a1 acme/app >/dev/null 2>&1
now="$(date +%s)"; printf '%s\n%s\n' "$now" "$now" >"$COPY.seeds-sent/a1"
a1_age() { local u="" w=""; read -r u w 2>/dev/null <"$COPY.backoff/a1" || return 0; echo "$(( $(date +%s) - 1 )) ${w:-0}" >"$COPY.backoff/a1"; }
a1_tick() { # N ROOT(1|0)
  if [ "$2" = 1 ]; then touch "$STUB_BOXES/a1.root"; else rm -f "$STUB_BOXES/a1.root"; fi
  MIRROR_DELTA_SEED_MIN=0 within 60 mirror_feed a1 acme/app >"$TMP/a1.$1" 2>&1
}
a1_host() { grep -c ' host$' "$BOXES_DIR/a1.time" 2>/dev/null || true; }
a1_host0="$(a1_host)"
a1_tick 1 1
t r8-1-root-refused yes "$(grep -q 'a1: its tips of acme/app are far behind the copy.*nothing built' "$TMP/a1.1" && echo yes || echo "no: $(cat "$TMP/a1.1")")"
t r8-1-root-nothing-built "$a1_host0" "$(a1_host)"
t r8-1-root-unfed 1 "$(awk '{print $1}' "$COPY.unfed/a1" 2>/dev/null)"
t r8-1-root-refusal-stands seeds "$(awk '{print $2}' "$COPY.refused/a1" 2>/dev/null)"
a1_age
a1_tick 2 0
t r8-1-current-said yes "$(grep -q 'a1: acme/app current, but its last ask was refused (seeds); its wait and failed count stand' "$TMP/a1.2" && echo yes || echo "no: $(cat "$TMP/a1.2")")"
t r8-1-current-keeps-unfed 1 "$(awk '{print $1}' "$COPY.unfed/a1" 2>/dev/null)"
t r8-1-current-keeps-wait "$MIRROR_BACKOFF_S" "$(awk '{print $2}' "$COPY.backoff/a1" 2>/dev/null)"
a1_age
a1_tick 3 1
t r8-1-again-unfed 2 "$(awk '{print $1}' "$COPY.unfed/a1" 2>/dev/null)"
t r8-1-again-wait-doubles $((MIRROR_BACKOFF_S * 2)) "$(awk '{print $2}' "$COPY.backoff/a1" 2>/dev/null)"
rm -f "$STUB_BOXES/a1.root"
MIRROR_FORCE=1 within 60 mirror_feed a1 acme/app >/dev/null 2>&1
t r8-1-force-ends-refusal absent "$([ -e "$COPY.refused/a1" ] || [ -e "$COPY.unfed/a1" ] && echo present || echo absent)"
rm -f "$STUB_BOXES/a1.recv"
# (F1a) The host's delta for the tips a box chose is its time.
fake_recv a2 "$prev"
within 60 mirror_feed a2 acme/app >/dev/null 2>&1
t r8-1-delta-time-counted yes "$(awk '$3 == "host" && $2 > 0 {n++} END {print n ? "yes" : "no"}' "$BOXES_DIR/a2.time" 2>/dev/null)"
rm -f "$STUB_BOXES/a2.recv"
# (F1b) Past its byte budget: nothing built, the refusal stands.
fake_recv a3 "$prev"
mkdir -p "$COPY.bytes"; echo "$(date +%s) $(_mirror_bytes_cap "$COPY")" >"$COPY.bytes/a3"
within 60 mirror_feed a3 acme/app >"$TMP/a3.1" 2>&1
t r8-1-bytes-refused yes "$(grep -q 'WARNING a3: sent all it may be sent of acme/app in 24h; nothing built' "$TMP/a3.1" && echo yes || echo "no: $(cat "$TMP/a3.1")")"
t r8-1-bytes-nothing-built 0 "$(grep -c ' host$' "$BOXES_DIR/a3.time" 2>/dev/null || true)"
t r8-1-bytes-refusal-stands bytes "$(awk '{print $2}' "$COPY.refused/a3" 2>/dev/null)"
rm -f "$STUB_BOXES/a3.recv"

# Round 8 (F3, honest.sh): a seed is counted only past the time its bytes
# are owed (scaled: MIRROR_SEED_RATE such that it is owed 3 s). One that
# unpacks in 1 s costs nothing; one that stalls 5 s pays the rest.
for b in s8 s9; do
  cat >"$STUB_BOXES/$b.recv" <<R
#!/usr/bin/env bash
[ "\$1" = --tips ] || sleep "\$(cat "$STUB_BOXES/$b.sleep")"
exec "$SHARED/bin/crew-mirror-recv.sh" "\$@"
R
  chmod +x "$STUB_BOXES/$b.recv"
done
echo 1 >"$STUB_BOXES/s8.sleep"; echo 5 >"$STUB_BOXES/s9.sleep"
s_rate=$(( $(seed_size) / 3 ))
for b in s8 s9; do MIRROR_SEED_RATE="$s_rate" within 60 mirror_feed "$b" acme/app >"$TMP/$b.1" 2>&1; done
t r8-3-honest-seed-fed "$(refs_of "$COPY")" "$(refs_of "$(replica s8 acme/app)")"
t r8-3-honest-seed-not-counted 0 "$(mirror_time_used s8)"
t r8-3-stalled-seed-pays-rest yes "$(u="$(mirror_time_used s9)"; [ "$u" -ge 1 ] && [ "$u" -le 3 ] && echo yes || echo "no: ${u}s")"
# Round 9 (stall.sh): a seed that fails — taken, then stalled to its 2 s
# deadline — is owed nothing: all of its time is counted.
cat >"$STUB_BOXES/s10.recv" <<'R'
#!/usr/bin/env bash
[ "$1" = --tips ] && exit 0
cat >/dev/null; sleep 30
R
chmod +x "$STUB_BOXES/s10.recv"
MIRROR_SEED_RATE="$s_rate" MIRROR_SEED_EXEC_S=2 within 60 mirror_feed s10 acme/app >"$TMP/s10.1" 2>&1
t r9-1-failed-seed-fails 1 "$(awk '{print $1}' "$COPY.unfed/s10" 2>/dev/null)"
t r9-1-failed-seed-counted yes "$(u="$(mirror_time_used s10)"; [ "$u" -ge 2 ] && echo yes || echo "no: ${u}s")"
rm -f "$STUB_BOXES/s10.recv"
rm -f "$STUB_BOXES"/s[89].*

# Round 6 (2): a seed put off after the box's own time use is not put first
# in line next pass. z1 takes the pass's seed; z2 spends 2 s of its 3 s on
# its tips, then its seed is put off.
cat >"$STUB_BOXES/z2.recv" <<R
#!/usr/bin/env bash
[ "\$1" != --tips ] || sleep 2
exec "$SHARED/bin/crew-mirror-recv.sh" "\$@"
R
chmod +x "$STUB_BOXES/z2.recv"
cp "$CONFIG_DIR/fleet.roster" "$TMP/roster.saved"
printf 'z1 claude builder\nz2 claude builder\n' >"$CONFIG_DIR/fleet.roster"
rm -f "$HOST_STATE_DIR/mirrors/fleet-a/pass.next"
MIRROR_FED=()
MIRROR_BOX_BUDGET_S=3 within 120 mirror_pass 0 >"$TMP/pass.out" 2>&1
t r6-2-seed-put-off yes "$(grep -q 'z2: its seed of acme/app waits for the next tick' "$TMP/pass.out" && echo yes || echo "no: $(cat "$TMP/pass.out")")"
t r6-2-self-put-off-not-first absent "$([ -e "$HOST_STATE_DIR/mirrors/fleet-a/pass.next" ] && echo "present: $(cat "$HOST_STATE_DIR/mirrors/fleet-a/pass.next")" || echo absent)"
# Round 7 (M2): the same for a seed that does not fit the pass's time — z3's
# own tips spent its turn, so it is not first in line; z4's did not, so it is.
cat >"$STUB_BOXES/z3.recv" <<R
#!/usr/bin/env bash
[ "\$1" != --tips ] || sleep 2
exec "$SHARED/bin/crew-mirror-recv.sh" "\$@"
R
chmod +x "$STUB_BOXES/z3.recv"
z_pass() { # Z — a pass of Z alone, whose seed cannot fit; prints who is first in line next
  printf '%s claude builder\n' "$1" >"$CONFIG_DIR/fleet.roster"
  rm -f "$HOST_STATE_DIR/mirrors/fleet-a/pass.next"
  MIRROR_FED=()
  MIRROR_BOX_BUDGET_S=3 MIRROR_PASS_BUDGET_S=10 MIRROR_SEED_EXEC_S=20 within 120 mirror_pass 0 >"$TMP/pass.$1" 2>&1
  cat "$HOST_STATE_DIR/mirrors/fleet-a/pass.next" 2>/dev/null || echo absent
}
z3_next="$(z_pass z3)"
z4_next="$(z_pass z4)"
t r7-m2-unfit-said yes "$(grep -q 'z3: its seed of acme/app .* does not fit' "$TMP/pass.z3" && echo yes || echo "no: $(cat "$TMP/pass.z3")")"
t r7-m2-self-unfit-not-first absent "$z3_next"
t r7-m2-unfit-first z4 "$z4_next"
rm -f "$HOST_STATE_DIR/mirrors/fleet-a/pass.next"
mv "$TMP/roster.saved" "$CONFIG_DIR/fleet.roster"
rm -f "$STUB_BOXES/z2.recv" "$STUB_BOXES/z3.recv"
# (sc_stall) A box that names HEAD~1 and stalls every send on its own
# deadline: a failure each time — a wait, the slow mark, an unfed count —
# never a free deferral.
cat >"$STUB_BOXES/w4.recv" <<R
#!/usr/bin/env bash
if [ "\$1" = --tips ]; then echo "$prev refs/heads/main"; exit 0; fi
cat >/dev/null; sleep 60
R
chmod +x "$STUB_BOXES/w4.recv"
for i in 1 2 3; do
  MIRROR_FED=()
  start="$(date +%s)"
  MIRROR_SEND_S=2 within 60 mirror_feed_member w4 >"$TMP/w4.$i" 2>&1
  echo "rc=$? took=$(( $(date +%s) - start ))" >>"$TMP/w4.$i"
  [ "$i" -eq 3 ] || rm -f "$COPY.backoff/w4"
done
t r5-1-stall-fails yes "$(grep -q 'w4 did not answer within 2s' "$TMP/w4.1" && grep -q '^rc=1 ' "$TMP/w4.1" && echo yes || echo "no: $(cat "$TMP/w4.1")")"
t r5-1-stall-bounded yes "$(awk -F'took=' '/^rc=/ { if ($2 > 15) bad = 1 } END { print bad ? "no" : "yes" }' "$TMP"/w4.[12])"
t r5-1-stall-slow-said yes "$(grep -q 'w4: answered slowly' "$TMP/w4.1" && echo yes || echo "no: $(cat "$TMP/w4.1")")"
t r5-1-stall-unfed-counts 3 "$(awk '{print $1}' "$COPY.unfed/w4" 2>/dev/null)"
t r5-1-stall-time-counted yes "$(u="$(mirror_time_used w4)"; [ "$u" -ge 6 ] && echo yes || echo "no: ${u}s")"
t r5-1-stall-waits yes "$([ "$(mirror_backoff_left "$COPY" w4)" -gt 0 ] && echo yes || echo no)"
# The defaults keep a delta's send inside the box's budget.
t r5-1-default-send-within-budget yes "$(env -u CREW_MIRROR_SEND_S -u CREW_MIRROR_BOX_BUDGET_S bash -c 'source "$1"; [ "$MIRROR_SEND_S" -lt "$MIRROR_BOX_BUDGET_S" ] && echo yes || echo "no: $MIRROR_SEND_S / $MIRROR_BOX_BUDGET_S"' _ "$SHARED/lib/host/mirror.sh")"
rm -f "$STUB_BOXES/w4.recv"

# Round 5 (2): a delta's bytes count too.
fake_recv k1 "$(git -C "$COPY" rev-parse main~1)"
within 60 mirror_feed k1 acme/app >/dev/null 2>&1
t r5-2-delta-bytes-counted yes "$(awk -v got="$(cat "$STUB_BOXES/k1.bytes" 2>/dev/null)" 'END { print (NR == 1 && $2 > 0 && $2 + 4096 >= got) ? "yes" : "no: " NR " lines, " $2 " of " got }' "$COPY.bytes/k1" 2>/dev/null)"
rm -f "$STUB_BOXES/k1.recv"
# Round 5 (3): the ledger is written beside and renamed, under its lock.
t r5-3-ledger-lock present "$([ -e "$COPY.bytes/k1.lock" ] && echo present || echo absent)"
t r5-3-no-temp-left 0 "$(find "$COPY.bytes" -name 'k1.??????' | wc -l)"
# Round 5 (4): the over-budget reason goes once the refused send fits again,
# looked at even when the box waits and nothing is sent; the floor ignores
# one older than the window.
now="$(date +%s)"
printf '%s 999999999 1 100\n' "$((now - 90000))" >"$COPY.bytes/k2"
mkdir -p "$COPY.overbudget" && printf '%s 999999999 1048576 100\n' "$((now - 90000))" >"$COPY.overbudget/k2"
_mirror_backoff_set "$COPY" k2
within 60 mirror_feed k2 acme/app >/dev/null 2>&1
t r5-4-overbudget-cleared-while-waiting absent "$([ -e "$COPY.overbudget/k2" ] && echo present || echo absent)"
printf '%s 5 1 100\n' "$((now - 90000))" >"$COPY.overbudget/k2"
find_out="$(cd "$ROOT/fleet-floor/server" && python3 -c '
import sys
from floor import mirror
print(len([f for f in mirror.findings(sys.argv[1], {"fleet-a": "x"}) if f["subject"] == "k2/acme/app"]))' "$HOST_STATE_DIR")"
t r5-4-floor-ignores-stale-overbudget 0 "$find_out"
rm -f "$COPY.overbudget/k2" "$COPY.backoff/k2"

# R4-5: in a pass, a seed runs on its own deadline, inside the pass's time
# and past the box's budget for the tick.
cat >"$STUB_BOXES/d4.recv" <<R
#!/usr/bin/env bash
[ "\$1" = --tips ] && exit 0
sleep 4; exec "$SHARED/bin/crew-mirror-recv.sh" "\$@"
R
chmod +x "$STUB_BOXES/d4.recv"
cp "$CONFIG_DIR/fleet.roster" "$TMP/roster.saved"
printf 'd4 claude builder\n' >"$CONFIG_DIR/fleet.roster"
MIRROR_FED=()
MIRROR_BOX_BUDGET_S=2 MIRROR_SEED_EXEC_S=20 within 120 mirror_pass 0 >"$TMP/pass.out" 2>&1
t r4-5-seed-own-deadline-past-box-budget "$(refs_of "$COPY")" "$(refs_of "$(replica d4 acme/app)")"
mv "$TMP/roster.saved" "$CONFIG_DIR/fleet.roster"
rm -f "$STUB_BOXES/d4.recv" "$HOST_STATE_DIR/mirrors/fleet-a/pass.next"

# The fleet is named, never guessed: no `default` copy.
t fleet-default-refused 2 "$(FLEET_ID=default; mirror_path acme/app >/dev/null 2>&1; echo $?)"
t fleet-unset-refused 2 "$(unset FLEET_ID; mirror_path acme/app >/dev/null 2>&1; echo $?)"
# shellcheck disable=SC2317 # fleet_dirs is called by mirror_fleet
t r2-fleet-default-dir-refused 2 "$(fleet_dirs() { printf 'default\t%s\n' "$CONFIG_DIR"; }; mirror_path acme/app >/dev/null 2>&1; echo $?)"
# shellcheck disable=SC2317 # fleet_dirs is called by mirror_fleet
t r2-fleet-named-dir-used "$HOST_STATE_DIR/mirrors/named/acme/app.git" "$(fleet_dirs() { printf 'other\t/x\nnamed\t%s\n' "$CONFIG_DIR"; }; mirror_path acme/app)"
t fleet-default-no-dir absent "$([ -e "$HOST_STATE_DIR/mirrors/default" ] && echo present || echo absent)"

# 10. The tick's pass: every running member, once; a stopped one untouched.
touch "$STUB_BOXES/b2.down"
MIRROR_FED=()
: >"$STUB_BOXES/exec.log"
mirror_pass 0 >"$TMP/pass.out" 2>&1
t pass-feeds-running 1 "$(execs b1)"
t r3-pass-keeps-fed-mark 1 "${MIRROR_FED[b1]:-unset}"
t pass-skips-stopped 0 "$(execs b2)"
rm -f "$STUB_BOXES/b2.down"
mirror_feed_member b2 >/dev/null 2>&1
t wake-feeds-member "$(refs_of "$COPY")" "$(refs_of "$(replica b2 acme/app)")"
before="$(execs b2)"
mirror_feed_member b2 >/dev/null 2>&1
t wake-feeds-once 0 "$(( $(execs b2) - before ))"

# Round 3 F5/F6: the pass's budget, and round robin. b1 answers slowly; with
# a 1 s budget the pass feeds b1 and leaves b2 first in line for the next.
PASS_NEXT="$HOST_STATE_DIR/mirrors/fleet-a/pass.next"
cat >"$STUB_BOXES/b1.recv" <<R
#!/usr/bin/env bash
[ "\$1" != --tips ] || sleep 2
exec "$SHARED/bin/crew-mirror-recv.sh" "\$@"
R
chmod +x "$STUB_BOXES/b1.recv"
MIRROR_FED=()
: >"$STUB_BOXES/exec.log"
start="$(date +%s)"
MIRROR_PASS_BUDGET_S=1 within 60 mirror_pass 0 >"$TMP/pass.out" 2>&1
t r3-f5-pass-budget-stops 0 "$(execs b2)"
t r3-f5-pass-budget-said yes "$(grep -q 'for feeds are spent; b2 and 0 more are first in line' "$TMP/pass.out" && echo yes || echo "no: $(cat "$TMP/pass.out")")"
t r3-f5-pass-budget-bounded yes "$([ $(( $(date +%s) - start )) -lt 15 ] && echo yes || echo "no: $(( $(date +%s) - start ))s")"
t r3-f6-pass-next-kept b2 "$(cat "$PASS_NEXT" 2>/dev/null)"
MIRROR_FED=()
: >"$STUB_BOXES/exec.log"
MIRROR_PASS_BUDGET_S=1 within 60 mirror_pass 0 >"$TMP/pass.out" 2>&1
t r3-f6-pass-starts-where-it-stopped b2 "$(awk 'NR == 1 {print $1}' "$STUB_BOXES/exec.log")"
rm -f "$STUB_BOXES/b1.recv"
MIRROR_FED=()
within 60 mirror_pass 0 >"$TMP/pass.out" 2>&1
t r3-f6-pass-whole-clears-next absent "$([ -e "$PASS_NEXT" ] && echo present || echo absent)"
# Fetches have the budget too.
MIRROR_FED=()
MIRROR_PASS_BUDGET_S=0 within 60 mirror_pass 0 >"$TMP/pass.out" 2>&1
t r3-f5-fetch-budget-said yes "$(grep -q 'for fetches are spent; acme/app and the rest are fetched first' "$TMP/pass.out" && echo yes || echo "no: $(cat "$TMP/pass.out")")"
rm -f "$PASS_NEXT"
# One seed a pass: the second new box is put off — no wait, no unfed count —
# and is first in line, and fed, the next tick.
cp "$CONFIG_DIR/fleet.roster" "$TMP/roster.saved"
printf 's1 claude builder\ns2 claude builder\n' >"$CONFIG_DIR/fleet.roster"
MIRROR_FED=()
within 120 mirror_pass 0 >"$TMP/pass.out" 2>&1
t r3-f5-one-seed-a-pass-first-fed "$(refs_of "$COPY")" "$(refs_of "$(replica s1 acme/app)")"
t r3-f5-one-seed-a-pass-second-put-off none "$(git -C "$(replica s2 acme/app)" rev-parse -q --verify HEAD 2>/dev/null || echo none)"
t r3-f5-put-off-said yes "$(grep -q 's2: its seed of acme/app waits for the next tick' "$TMP/pass.out" && echo yes || echo "no: $(cat "$TMP/pass.out")")"
t r3-f5-put-off-no-wait absent "$([ -e "$COPY.backoff/s2" ] && echo present || echo absent)"
t r3-f5-put-off-not-unfed absent "$([ -e "$COPY.unfed/s2" ] && echo present || echo absent)"
t r3-f6-put-off-first-next s2 "$(cat "$PASS_NEXT" 2>/dev/null)"
MIRROR_FED=()
: >"$STUB_BOXES/exec.log"
within 120 mirror_pass 0 >"$TMP/pass.out" 2>&1
t r3-f6-put-off-runs-first s2 "$(awk 'NR == 1 {print $1}' "$STUB_BOXES/exec.log")"
t r3-f5-put-off-fed-next "$(refs_of "$COPY")" "$(refs_of "$(replica s2 acme/app)")"
mv "$TMP/roster.saved" "$CONFIG_DIR/fleet.roster"
sed -i '/^HOST_MIRROR=/d' "$CONFIG_DIR/fleet.conf"
MIRROR_FED=()
: >"$STUB_BOXES/exec.log"
mirror_pass 0 >/dev/null 2>&1
mirror_feed_member b1 >/dev/null 2>&1
t switch-off-again-feeds-nothing 0 "$(execs b1)"
t switch-off-removes-copies absent "$([ -e "$HOST_STATE_DIR/mirrors/fleet-a" ] && echo present || echo absent)"

# 11. The CLI's doors to it: sourced, every wake feeds, every tick passes, a verb.
CLI="$ROOT/cli/crew"
body_of() { awk -v f="$1() {" 'index($0, f) == 1 {on=1} on {print} on && /^}/ {exit}' "${CREW_CLI_SOURCES[@]}"; }
t cli-sources-mirror 1 "$(cat "${CREW_CLI_SOURCES[@]}" | grep -c '^source "$CREW_ROOT/shared/lib/host/mirror.sh"$')"
t cli-wake-feeds 1 "$(body_of tick_restage | grep -c 'mirror_feed_member "$name" >/dev/null 2>"$feed_err"')"
t cli-tick-passes 1 "$(body_of tick_run | grep -c '^  mirror_pass "$dry"$')"
t cli-fleet-rm-forgets 1 "$(body_of fleet_rm_run | grep -c '^  mirror_forget "$1"$')"
t cli-verb-row 1 "$(cat "${CREW_CLI_SOURCES[@]}" | grep -c '^  "mirror^.*^cmd_mirror"$')"
out="$(CREW_CONFIG_DIR="$CONFIG_DIR" bash "$CLI" help mirror 2>&1)"
t cli-help-mirror yes "$(grep -q 'crew mirror \[status\] | sync | feed \[--force\] <box>' <<<"$out" && echo yes || echo "no: $out")"
t r3-cli-feed-force 1 "$(body_of cmd_mirror | grep -c 'MIRROR_FORCE="$force" mirror_feed "$1" "$repo"')"
t r3-cli-box-rm-resets 1 "$(body_of box_rm_forget | grep -c '^  mirror_box_reset "$b"$')"
t r3-cli-hire-resets 1 "$(body_of hire_box | grep -c '^  mirror_box_reset "$name"$')"

suite_finish
