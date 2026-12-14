#!/usr/bin/env bash
# shared/test/cli-fleets.sh — several fleets on one host (#814) and the
# one-member `crew up <box>` the floor's Create runs (#815), offline.
#
# The host is a shim: `box` answers a fixed inventory and logs every call, `gh`
# answers one board. Two fleet definitions sit where the CLI looks for them —
# two fleets in the service's index (`dev` and `lf`, under a fixture data dir)
# (~/.config/crew/fleets/lf) — and every row reads what the CLI printed and
# which box calls it made.
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=shared/test/lib.sh
source "$HERE/lib.sh"
CLI="$ROOT/cli/crew"
# shellcheck source=shared/lib/platform.sh
source "$ROOT/shared/lib/platform.sh"
export CREW_PLATFORM_BOX_MIN
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
unset CREW_CONFIG_DIR CREW_EXPECT_OPERATOR_CONFIG
unset CREW_FLEET CREW_FLEETS_DIR CREW_ROSTER CREW_FLOOR_STORE CREW_FLEET_WALK
# Empty at the start, as every suite's is; the fleets below are made in it.
export XDG_CONFIG_HOME="$TMP/xdg-empty"
export CREW_HOST_STATE_DIR="$TMP/hoststate"
SHIM="$TMP/shim"; STATE="$TMP/state"
mkdir -p "$XDG_CONFIG_HOME" "$SHIM" "$STATE"
export CF_STATE="$STATE"

# The host: alpha and beta (the dev fleet's) and floor1 exist; floor2 does
# not. A box's state is <box>.state (running when absent).
cat >"$SHIM/box" <<'EOF'
#!/usr/bin/env bash
set -u
cmd="${1:-}"; shift || true
printf '%s %s\n' "$cmd" "${1:-}" >>"$CF_STATE/calls"
boxes="alpha beta floor1 ${CF_EXTRA_BOXES:-}"
state_of() { cat "$CF_STATE/$1.state" 2>/dev/null || echo running; }
case "$cmd" in
  --version|-V) printf 'box %s (/opt/box/versions/%s)\n' "$CREW_PLATFORM_BOX_MIN" "$CREW_PLATFORM_BOX_MIN" ;;
  list)
    if [ "${1:-}" = --json ]; then
      printf '['; sep=""
      for n in $boxes; do printf '%s{"name":"%s","state":"%s"}' "$sep" "$n" "$(state_of "$n")"; sep=,; done
      printf ']\n'
    else printf 'NAME\n'; printf '%s\n' $boxes; fi ;;
  info)
    case " $boxes " in *" $1 "*) printf '[{"name":"%s","status":"%s"}]\n' "$1" "$(state_of "$1")" ;; *) exit 1 ;; esac ;;
  start) echo running >"$CF_STATE/$1.state" ;;
  # A box taken down stays up to the shim, unless a test asks it to record.
  down) [ -z "${CF_DOWN_RECORDS:-}" ] || echo stopped >"$CF_STATE/$1.state" ;;
  exec)
    # Unreachable, unless a test answers for the box (CF_EXEC_OK): then each
    # command run in it is logged, the user read, the drain probe answered,
    # a drain's record given, and its re-stage answered as $CF_STATE/<box>.rs
    # says: veto (the box's veto LEFT UNCHANGED its repos.txt), fail, or
    # nosync (an old box with no registry-sync.sh).
    [ -n "${CF_EXEC_OK:-}" ] || exit 1
    printf '%s\n---\n' "$*" >>"$CF_STATE/exec"
    case "$*" in
      */etc/passwd*) echo agent ;;
      # rig's convergence marker, for a box a test hires (CF_RIG_OK).
      */etc/rig/role*) [ -n "${CF_RIG_OK:-}" ] || exit 1; printf 'probe=ok\nmarker=role=claude-box tenant=yes host=no\n' ;;
      *'echo "::logstart"'*)
        echo "drain $1" >>"$CF_STATE/calls"
        printf '::engine 9.9.9\n::integrity current\n::agent claude\n::uptime 1\n::now 2026-10-23T12:00:00Z\n::tickhealthstart\n::tickhealthend\n::tickage 30\n::gh nofail\n::vendor nofail\n::suppression \n::limitdropped 0\n::limitstart\n::limitend\n::cron 1\n::paused 0\n::vitals \n::logstart\n2026-10-23T11:00:00Z duty run start\n::logend\n::statefiles .identity\n::filestart .identity\nbot\n::fileend\n::logfrom 1\n::logtotal 1\n::filestart duty.log\n2026-10-23T11:00:00Z duty run start\n::fileend\n' ;;
      # The lift's own hold on the duty lock (#1028 r10 F3a): not taken under
      # a run, nor when $CF_STATE/<box>.nolock says a run beat it to it.
      # Held, it reads as a run to the probe ($CF_STATE/<box>.held) until the
      # stop hold's release lets it go, or the box goes down.
      *'# crew-restage-lock'*)
        echo "lock-take $1" >>"$CF_STATE/calls"
        if [ -f "$CF_STATE/$1.busy" ] || [ -f "$CF_STATE/$1.nolock" ] || [ -f "$CF_STATE/$1.held" ]; then echo "held 0"
        else : >"$CF_STATE/$1.held"; echo "held 1"; fi ;;
      *'.crew-stop-hold'*'mine=0'*)
        echo "lock-drop $1" >>"$CF_STATE/calls"; rm -f "$CF_STATE/$1.held" ;;
      *.duty.lock*)
        if [ -f "$CF_STATE/$1.unreadable" ]; then echo "unreadable -1"
        elif [ -f "$CF_STATE/$1.busy" ] || [ -f "$CF_STATE/$1.held" ]; then echo "busy 30"; else echo "idle 0"; fi ;;
      *'df -Pk'*) echo 1000000 ;;
      *registry-sync*)
        case "$(cat "$CF_STATE/$1.rs" 2>/dev/null)" in
          veto) echo "crew: $1: repos.txt diverged from its last transported value — LEFT UNCHANGED" ;;
          fail) exit 1 ;;
          nosync) echo "bash: /home/agent/duty/bin/registry-sync.sh: No such file or directory" >&2; exit 127 ;;
        esac ;;
    esac ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$SHIM/box"
cat >"$SHIM/gh" <<'EOF'
#!/usr/bin/env bash
case "$1 $2" in
  "auth status") exit 0 ;;
  "issue list") printf 'I 14 2026-10-23T08:00:00Z needs-triage -\n' ;;
  "pr list") : ;;
  "api graphql") : ;;
  *) exit 1 ;;
esac
EOF
chmod +x "$SHIM/gh"
export PATH="$SHIM:$PATH"
crew() { bash "$CLI" "$@"; }
capture() { OUT="$(crew "$@" 2>&1)"; RC=$?; }
calls() { grep -c "^$1" "$STATE/calls" 2>/dev/null || true; }
FLEETS="$TMP/data/fleets"
export CREW_DATA_DIR="$TMP/data" CREW_ETC_DIR="$TMP/etc"

# --- init --fleet: a new, EMPTY fleet in the index ----------------------------
capture init --fleet lf
t init-fleet-exits-0 0 "$RC"
t init-fleet-names-the-directory 1 "$(grep -c "initialized fleet 'lf': $FLEETS/lf (no members yet)" <<<"$OUT")"
t init-fleet-roster-has-no-member 0 "$(grep -cvE '^[[:space:]]*(#|$)' "$FLEETS/lf/fleet.roster")"
t init-fleet-roster-keeps-the-header 1 "$([ -s "$FLEETS/lf/fleet.roster" ] && echo 1 || echo 0)"
t init-fleet-repo-is-the-shipped-empty-one 'FLEET_REPO=""' "$(grep '^FLEET_REPO=' "$FLEETS/lf/fleet.conf")"
t init-fleet-writes-no-repos-txt no "$([ -e "$FLEETS/lf/repos.txt" ] && echo yes || echo no)"
cf_have=0; for cf_f in fleet.conf notify-repos.txt doctrine.conf; do [ ! -f "$FLEETS/lf/$cf_f" ] || cf_have=$((cf_have + 1)); done
t init-fleet-carries-the-whole-definition 3 "$cf_have"
capture init --fleet lf
t init-fleet-refuses-an-existing-fleet 1 "$RC"
t init-fleet-refusal-names-it 1 "$(grep -c "refusing to overwrite existing fleet 'lf'" <<<"$OUT")"
capture init --fleet Bad_Id
t init-fleet-bad-id-is-2 2 "$RC"
capture init --fleet ok "$TMP/somewhere"
t init-fleet-takes-no-directory 2 "$RC"
capture --fleet
t fleet-flag-needs-a-value 2 "$RC"

# --- one fleet on the host is selected; the caller's home is never read (#822) ----
printf 'floor1 claude triage\nfloor2 claude triage\n' >>"$FLEETS/lf/fleet.roster"
mkdir -p "$XDG_CONFIG_HOME/crew"; cp "$ROOT"/examples/fleet.conf "$XDG_CONFIG_HOME/crew/"
printf 'homeonly claude builder\n' >"$XDG_CONFIG_HOME/crew/fleet.roster"
capture up --dry-run
t one-fleet-host-resolves-it 1 "$(grep -c '^floor1: WOULD' <<<"$OUT")"
t one-fleet-host-is-not-the-examples 0 "$(grep -c 'NO operator fleet definition' <<<"$OUT")"
t the-callers-home-config-is-never-read 0 "$(grep -c '^homeonly' <<<"$OUT")"
capture init
t plain-init-needs-a-directory 2 "$RC"
t plain-init-names-the-fleet-form 1 "$(grep -c 'crew init --fleet <id>' <<<"$OUT")"

# --- a second fleet: dev, with alpha and beta --------------------------------------
capture init --fleet dev
printf 'alpha claude builder\nbeta codex reviewer\n' >>"$FLEETS/dev/fleet.roster"

# --- selection: --fleet anywhere, --fleet=, CREW_FLEET ----------------------------
capture up --dry-run
t several-fleets-and-none-named-is-2 2 "$RC"
t several-fleets-are-named 1 "$(grep -c '2 fleets on this host (dev lf): name one with --fleet <id>' <<<"$OUT")"
# The floor's logins are the host's, not a fleet's (#923): with several
# fleets, `crew operator` needs no --fleet (the rc29 drill's service leg).
capture operator list
t operator-is-host-wide-with-several-fleets "0 0" "$RC $(grep -c 'name one with --fleet' <<<"$OUT")"
capture --fleet dev up --dry-run
t fleet-dev-is-dev 1 "$(grep -c '^alpha: ' <<<"$OUT")"
t fleet-dev-reads-no-lf-member 0 "$(grep -c '^floor' <<<"$OUT")"
capture --fleet lf up --dry-run
t fleet-before-the-verb-selects-it "2 0" "$(grep -oE '^floor[12]: ' <<<"$OUT" | sort -u | grep -c .) $(grep -c '^alpha' <<<"$OUT")"
capture up --dry-run --fleet lf
t fleet-after-the-verb-selects-it 2 "$(grep -oE '^floor[12]: ' <<<"$OUT" | sort -u | grep -c .)"
capture up --dry-run --fleet=lf
t fleet-equals-form-selects-it 2 "$(grep -oE '^floor[12]: ' <<<"$OUT" | sort -u | grep -c .)"
OUT="$(CREW_FLEET=lf bash "$CLI" up --dry-run 2>&1)"
t crew-fleet-env-selects-it 2 "$(grep -oE '^floor[12]: ' <<<"$OUT" | sort -u | grep -c .)"
OUT="$(CREW_FLEET=lf bash "$CLI" --fleet dev up --dry-run 2>&1)"
t fleet-flag-beats-the-env 1 "$(grep -c '^alpha: ' <<<"$OUT")"
capture --fleet nope up --dry-run
t unknown-fleet-is-1 1 "$RC"
t unknown-fleet-says-how-to-make-it 1 "$(grep -c "no fleet 'nope' in $FLEETS .*crew init --fleet nope" <<<"$OUT")"
capture --fleet NOPE up --dry-run
t invalid-fleet-id-is-2 2 "$RC"

# --- crew up <box>: one member, and only it ---------------------------------------
capture --fleet lf up floor2 --dry-run
t up-box-plans-that-member "1 1" "$(grep -c '^floor2: WOULD create' <<<"$OUT") $(grep -c '^floor2: WOULD hire' <<<"$OUT")"
t up-box-plans-no-other-member 0 "$(grep -c '^floor1' <<<"$OUT")"
t up-box-summary-counts-one 1 "$(grep -c '^up --dry-run: 1 would be created, 0 started, 1 hired$' <<<"$OUT")"
capture --fleet lf up --dry-run floor2
t up-box-in-either-order 1 "$(grep -c '^floor2: WOULD create' <<<"$OUT")"
capture --fleet lf up alpha --dry-run
t up-box-refuses-a-non-member 1 "$RC"
t up-box-refusal-names-the-roster 1 "$(grep -c "'alpha' is not a member of this fleet's roster" <<<"$OUT")"
capture --fleet lf up floor1 floor2
t up-box-takes-one-member 2 "$RC"
echo stopped >"$STATE/floor1.state"; : >"$STATE/calls"
capture --fleet lf up floor1
t up-box-starts-only-that-member "1 0 0" "$(calls 'start floor1') $(calls 'start alpha') $(calls 'new ')"
t up-box-off-roster-list-names-the-owning-fleet 1 "$(grep -cx '  alpha  (fleet dev)' <<<"$OUT")"
rm -f "$STATE/floor1.state"

# --- a box belongs to exactly one fleet --------------------------------------------
printf 'alpha claude builder\n' >>"$FLEETS/lf/fleet.roster"
capture --fleet lf up --dry-run
t foreign-box-dry-run-would-refuse 1 "$(grep -c "^alpha: WOULD REFUSE — fleet 'dev' on this host already lists it" <<<"$OUT")"
t foreign-box-dry-run-plans-nothing-for-it 0 "$(grep -c '^alpha: WOULD hire' <<<"$OUT")"
: >"$STATE/calls"
capture --fleet lf up alpha
t foreign-box-up-is-1 1 "$RC"
t foreign-box-up-says-refused 1 "$(grep -c "^alpha: REFUSED — fleet 'dev' on this host already lists it" <<<"$OUT")"
t foreign-box-up-touches-nothing "0 0" "$(calls 'start alpha') $(calls 'new alpha')"
capture --fleet lf hire alpha
t foreign-box-hire-is-1 1 "$RC"
t foreign-box-hire-names-the-fleet 1 "$(grep -c "crew hire refuses alpha: fleet 'dev' on this host already lists it" <<<"$OUT")"
capture --fleet lf hire-all
t foreign-box-hire-all-refuses-it 1 "$(grep -c "^alpha: REFUSED — fleet 'dev'" <<<"$OUT")"
# Symmetric: once a hand edit puts a box in two rosters, NEITHER fleet may hire
# it — the dev fleet is refused naming lf, as lf was refused naming it.
capture --fleet dev hire alpha
t two-rosters-refuse-from-both-sides 1 "$(grep -c "crew hire refuses alpha: fleet 'lf' on this host already lists it" <<<"$OUT")"
sed -i '/^alpha /d' "$FLEETS/lf/fleet.roster"

# --- the host schedule walks every fleet --------------------------------------------
capture tick --dry-run
t walk-tick-visits-the-dev-fleet 1 "$(grep -c "^== fleet dev ($FLEETS/dev)$" <<<"$OUT")"
t walk-tick-visits-the-index-fleet 1 "$(grep -c "^== fleet lf ($FLEETS/lf)$" <<<"$OUT")"
t walk-tick-runs-one-tick-per-fleet 2 "$(grep -c '^tick: started' <<<"$OUT")"
capture --fleet lf tick --dry-run
t an-explicit-fleet-is-not-walked 0 "$(grep -c '^== fleet' <<<"$OUT")"
OUT="$(CREW_CONFIG_DIR="$FLEETS/lf" bash "$CLI" tick --dry-run 2>&1)"
t an-explicit-config-dir-is-not-walked 0 "$(grep -c '^== fleet' <<<"$OUT")"
capture restart nosuchbox
t restart-without-all-is-not-walked 0 "$(grep -c '^== fleet' <<<"$OUT")"
echo 'HOST_SCHEDULE=off' >>"$FLEETS/dev/fleet.conf"
capture tick --dry-run
t walk-skips-a-fleet-off-the-schedule 1 "$(grep -c '^== fleet dev: off the host schedule (HOST_SCHEDULE=off in ' <<<"$OUT")"
t walk-off-the-schedule-runs-no-tick-there 1 "$(grep -c '^tick: started' <<<"$OUT")"
capture --fleet dev tick --dry-run
t an-explicit-fleet-runs-even-off-the-schedule 1 "$(grep -c '^tick: started' <<<"$OUT")"
sed -i '/^HOST_SCHEDULE=off$/d' "$FLEETS/dev/fleet.conf"

# --- the host's budget across fleets (#935) -----------------------------------------
# alpha and beta (dev; builder and reviewer, m: 4 cpu, 8 GiB each) run; lf's
# triage member floor1 (s: 2 cpu, 4 GiB) is stopped and the board gives triage
# a reason to wake. One host pass weighs every fleet's awake boxes.
echo 'FLEET_REPO=o/r' >>"$FLEETS/lf/fleet.conf"
echo stopped >"$STATE/floor1.state"
sed -i '/^floor2 /d' "$FLEETS/lf/fleet.roster"
export CREW_HOST_CPUS=16 CREW_HOST_MEM_AVAILABLE_BYTES=$((64 * 1024 ** 3))
# 24 GiB less the 2 GiB reserve and its 10%: 19.6 GiB for boxes. 16 are awake
# and floor1 asks 4: held, by memory, not by a count.
export CREW_HOST_MEM_BYTES=$((24 * 1024 ** 3))
capture --fleet lf tick --dry-run
t host-pass-weighs-every-fleets-awake-memory 1 "$(grep -c '^host: memory 16GiB of 19GiB awake (2 boxes) · cpu 8 of 32$' <<<"$OUT")"
t host-memory-holds-the-member 1 "$(grep -c '^  floor1: held — memory: 16GiB of 19GiB awake, it needs 4GiB; why=triage#o/r#14,board#o/r$' <<<"$OUT")"
export CREW_HOST_MEM_BYTES=$((32 * 1024 ** 3))
capture --fleet lf tick --dry-run
t host-memory-with-room-starts-it 1 "$(grep -c '^  floor1: starting why=' <<<"$OUT")"
t host-a-count-is-no-longer-the-default 0 "$(grep -c 'host cap' <<<"$OUT")"
# The host's own ceiling, from host.conf.
capture policy set HOST_MAX_RUNNING=2
t policy-set-exits-0 0 "$RC"
t policy-set-writes-host-conf 1 "$(grep -c '^HOST_MAX_RUNNING="2"$' "$CREW_HOST_STATE_DIR/host.conf")"
capture --fleet lf tick --dry-run
t host-cap-holds-the-member 1 "$(grep -c '^  floor1: held — host cap: 2 of 2 boxes running across the host.s fleets; why=' <<<"$OUT")"
t host-line-names-the-ceiling 1 "$(grep -c '· at most 2 boxes$' <<<"$OUT")"
capture policy set HOST_MAX_RUNNING=
capture --fleet lf tick --dry-run
t policy-cleared-starts-it 1 "$(grep -c '^  floor1: starting why=' <<<"$OUT")"
# A fleet's own HOST_MAX_RUNNING (before host.conf) stands in, and is said.
echo 'HOST_MAX_RUNNING=2' >>"$FLEETS/lf/fleet.conf"
capture --fleet lf tick --dry-run
t legacy-fleet-cap-still-holds 1 "$(grep -c '^  floor1: held — host cap: 2 of 2' <<<"$OUT")"
t legacy-fleet-cap-is-said 1 "$(grep -c "HOST_MAX_RUNNING=2 is fleet lf's own setting standing in for the host's" <<<"$OUT")"
# A box another fleet's operator holds counts while it still holds its memory
# — running, as this fleet's own count reads it (#898) — and not once stopped.
mkdir -p "$FLEETS/dev/store/paused"; : >"$FLEETS/dev/store/paused/alpha"
capture --fleet lf tick --dry-run
t host-cap-a-held-box-elsewhere-still-running-counts 1 "$(grep -c '^  floor1: held — host cap: 2 of 2' <<<"$OUT")"
echo stopped >"$STATE/alpha.state"
capture --fleet lf tick --dry-run
t host-cap-a-held-box-elsewhere-once-stopped-does-not-count 1 "$(grep -c '^  floor1: starting why=' <<<"$OUT")"
rm -f "$STATE/alpha.state" "$FLEETS/dev/store/paused/alpha"
sed -i '/^HOST_MAX_RUNNING=2$/d' "$FLEETS/lf/fleet.conf"
# The walk: one host pass after every fleet's, its candidates from both.
capture tick --dry-run
t walk-ends-in-one-host-pass 1 "$(grep -c '^== host$' <<<"$OUT")"
t walk-fleet-passes-hand-candidates-to-the-host 1 "$(grep -c 'candidates 1 for the host' <<<"$OUT")"
t walk-host-pass-starts-it 1 "$(grep -c '^  floor1: starting why=' <<<"$OUT")"
# crew policy reads back, and refuses what a key does not take.
capture policy
t policy-shows-the-budget 1 "$(grep -c '^budget: memory ' <<<"$OUT")"
capture policy set HOST_CPU_RATIO_PCT=abc
t policy-refuses-a-bad-value 2 "$RC"
capture policy set NOPE=1
t policy-refuses-an-unknown-key 2 "$RC"
capture policy --json
t policy-json-parses 1 "$(jq -e '.budget.memory_bytes > 0' <<<"$OUT" >/dev/null && echo 1 || echo 0)"

# --- one repository per fleet (#1014) -------------------------------------------
# FLEET_REPO in fleet.conf names it; a second is refused at init; a fleet still
# naming its work in repos.txt does not run until migrated, and one listing
# several is refused, naming them, until it is split.
capture init --fleet one --repo o/one --repo o/two
t init-a-second-repo-is-refused 2 "$RC"
t init-second-repo-refusal-says-one-fleet-one-repo 1 "$(grep -c 'one fleet, one repository (#1014): --repo is given once' <<<"$OUT")"
t init-a-second-repo-makes-no-fleet no "$([ -e "$FLEETS/one" ] && echo yes || echo no)"
for cf_bad in 'o/..' 'o/.' '../x' 'o//r' 'o/r/x' '-o/r' 'o/r x'; do
  capture init --fleet one --repo "$cf_bad"
  t "init-refuses-repo-$cf_bad" "2 1" "$RC $(grep -c "^crew: --repo is owner/repo, not '$cf_bad'$" <<<"$OUT")"
done
capture init --fleet one --repo o/one
t init-repo-is-the-fleet-repo-key 1 "$(grep -c '^FLEET_REPO=o/one$' "$FLEETS/one/fleet.conf")"
t init-repo-key-is-set-once 1 "$(grep -c '^FLEET_REPO=' "$FLEETS/one/fleet.conf")"
t init-repo-writes-no-repos-txt no "$([ -e "$FLEETS/one/repos.txt" ] && echo yes || echo no)"

# THE TWO READERS AGREE (#1028 review L1, L2): the CLI's fleet_repo_in and the
# floor's fleetrepo.of, on what an operator's hand leaves in fleet.conf. Each
# row is INPUT (printf %b) and the repository both must read — empty when it
# names none, which is said by fleet_repo_problem, never silently dropped.
cf_fns="$(for cf_f in fleet_repo_valid fleet_repo_value fleet_repo_raw fleet_repo_in; do sed -n "/^$cf_f() {/,/^}/p" "${CREW_CLI_SOURCES[@]}"; done)"
cf_re="$(grep -h "^FLEET_REPO_RE=" "${CREW_CLI_SOURCES[@]}")"
cf_dir="$TMP/readers"; mkdir -p "$cf_dir"; cf_n=0
while IFS='|' read -r cf_in cf_want; do
  [ -n "$cf_in" ] || continue
  cf_n=$((cf_n + 1))
  printf '%b' "$cf_in" >"$cf_dir/fleet.conf"
  cf_bash="$(bash -c "$cf_re; $cf_fns"'; fleet_repo_in "$1"' _ "$cf_dir/fleet.conf")"
  cf_py="$(PYTHONPATH="$ROOT/fleet-floor/server" python3 -c 'import sys; from floor import fleetrepo as F; print(F.of(sys.argv[1]) or "")' "$cf_dir" 2>&1)"
  t "readers-$cf_n-$cf_in" "$cf_want|$cf_want" "$cf_bash|$cf_py"
done <<'ROWS'
FLEET_REPO=o/r\n|o/r
FLEET_REPO=o/r\r\n|o/r
FLEET_REPO=o/r \t\n|o/r
FLEET_REPO=o/r \r\n|
FLEET_REPO=o/r\t\r\n|
FLEET_REPO=o/\x00r\n|
FLEET_REPO=o/r\x00\n|
FLEET_REPO=o/r\x00 \n|
FLEET_REPO="o/r"\n|o/r
FLEET_REPO='o/r'\n|o/r
FLEET_REPO=""o/r""\n|o/r
FLEET_REPO=o\\/r\n|o/r
export FLEET_REPO=o/r\n|o/r
export\tFLEET_REPO="o/r"  # its one\n|o/r
  FLEET_REPO=o/r\n|o/r
FLEET_REPO=o/r # the one\n|o/r
FLEET_REPO=o/r\n#FLEET_REPO=x/y\n|o/r
FLEET_REPO=x/y\nFLEET_REPO=o/r\n|o/r
FLEET_REPO=o/r.git\n|o/r.git
FLEET_REPO=o/.github\n|o/.github
FLEET_REPO=o/r|o/r
FLEET_REPO=o/r#c\n|
FLEET_REPO="o/r # c"\n|
FLEET_REPO=o/r x\n|
FLEET_REPO= o/r\n|
FLEET_REPO=o/r;x\n|
FLEET_REPO=$X\n|
FLEET_REPO="o/$X"\n|
FLEET_REPO="o/r\n|
FLEET_REPO="o/r'\n|
FLEET_REPO=o/r\nFLEET_REPO=\n|
FLEET_REPO=o/r\nFLEET_REPO=""\n|
FLEET_REPO=o/r\nFLEET_REPO=bad value\n|
FLEET_REPO=..\n|
FLEET_REPO=o/..\n|
FLEET_REPO=o/.\n|
FLEET_REPO=-o/r\n|
FLEET_REPO=o/r/x\n|
FLEET_REPO=o//r\n|
FLEET_REPO=o/r\xc2\xa0\n|
FLEET_REPO=o/r\xe2\x80\x83\n|
FLEET_REPO=o/r\x0b\n|
FLEET_REPO=o/r\x0c\n|
FLEET_REPO=o/r\x85\n|
FLEET_REPO=o/r\xff\n|
FLEET_REPO=o/r\xc3\x84\n|
fleet_repo=o/r\n|
FLEET_REPO = o/r\n|
ROWS

# A NUL in a legacy list is read alike by both (#1028 review r3).
printf 'o/a\000b\no/c\n' >"$cf_dir/repos.txt"
t legacy-reader-nul-agrees "$(PYTHONPATH="$ROOT/fleet-floor/server" python3 -c 'import sys; from floor import fleetrepo as F; print("|".join(F.legacy_entries(sys.argv[1])))' "$cf_dir/repos.txt")" \
  "$(bash -c "$(sed -n '/^fleet_legacy_entries() {/,/^}/p' "${CREW_CLI_SOURCES[@]}")"'; fleet_legacy_entries "$1"' _ "$cf_dir/repos.txt" | paste -sd'|' -)"
# A legacy fleet listing several repositories: the repos.txt read as the box
# read it (read_repo_list: an inline comment off, each once).
export CF_EXTRA_BOXES="mr-tri mr-op"
capture init --fleet mr
printf 'mr-tri claude triage\nmr-op claude builder\n' >>"$FLEETS/mr/fleet.roster"
printf '# legacy\no/a  # the first\n o/b \no/c\no/a\n' >"$FLEETS/mr/repos.txt"
echo stopped >"$STATE/mr-op.state"
mkdir -p "$FLEETS/mr/store/intent"; printf 'stopped 2026-12-01T00:00:00Z dan\n' >"$FLEETS/mr/store/intent/mr-op"
cf_mr_problem="$FLEETS/mr works 3 repositories (o/a o/b o/c) in repos.txt — one fleet, one repository (#1014): it does not run until it is split. Keep one with: crew --fleet mr fleet migrate-repo --keep <owner/name>; and make a fleet for each of the others: crew init --fleet <id> --repo <owner/name>"
# Every verb that starts, stages or arms work is refused, saying why.
for cf_v in new create-all hire hire-all up restart resize reset start resume upgrade maintain gold; do
  capture --fleet mr "$cf_v" mr-tri
  t "legacy-several-repos-$cf_v-refused" "1 1" "$RC $(grep -cxF "crew: $cf_v refuses: $cf_mr_problem" <<<"$OUT")"
done
t legacy-refusals-stop-nobody no "$([ -e "$FLEETS/mr/store/intent/mr-tri" ] && echo yes || echo no)"
capture --fleet mr status
t legacy-several-repos-status-says-it 1 "$(grep -cxF "warning: $cf_mr_problem" <<<"$OUT")"
capture --fleet mr up --dry-run
t legacy-dry-run-is-not-refused "0 1" "$RC $(grep -cxF "warning: $cf_mr_problem" <<<"$OUT")"
# The host's own hands are not gated: a refused fleet stays under its control.
for cf_m in "--sleep mr-tri disk 99999" "--evict mr-tri" "--hold mr-tri build 123"; do
  # shellcheck disable=SC2086  # the internal mode's words
  OUT="$(CREW_SCHED_INTERNAL=1 CREW_FLEET_WALK=1 CREW_CONFIG_DIR="$FLEETS/mr" bash "$CLI" tick $cf_m 2>&1)"
  t "legacy-protective-tick-${cf_m%% *}-is-not-refused" 0 "$(grep -c 'refuses' <<<"$OUT")"
done
OUT="$(CREW_SCHED_INTERNAL=1 CREW_FLEET_WALK=1 CREW_CONFIG_DIR="$FLEETS/mr" bash "$CLI" tick --restage mr-tri 2>&1)"
t legacy-restage-is-refused 1 "$(grep -cxF "crew: tick refuses: $cf_mr_problem" <<<"$OUT")"
# THE REFUSED TICK HOLDS THE FLEET (#1028 review H1): its running member is
# stopped gracefully as the host (no new claim; stopped once idle), the
# operator's own stop is left alone, and the alert is sent once.
cat >"$TMP/alert.sh" <<EOF
#!/usr/bin/env bash
cat >>"$TMP/alerts"
EOF
chmod +x "$TMP/alert.sh"; : >"$TMP/alerts"
printf 'FLEET_FLOOR_ALERT_CHANNEL="%s"\n' "$TMP/alert.sh" >>"$FLEETS/mr/fleet.conf"
capture --fleet mr tick
t legacy-tick-refused "1 1" "$RC $(grep -cxF "crew: tick refuses: $cf_mr_problem" <<<"$OUT")"
t legacy-tick-stops-the-running-member "stopped host(#1014) stopping" "$(awk '{print $1, $3, $4}' "$FLEETS/mr/store/intent/mr-tri")"
t legacy-tick-says-it-is-stopping 1 "$(grep -c '^  mr-tri: stopping — it finishes the run it is in' <<<"$OUT")"
t legacy-tick-leaves-the-operators-stop "stopped dan" "$(awk '{print $1, $3}' "$FLEETS/mr/store/intent/mr-op")"
t legacy-tick-alerts 1 "$(grep -cF "fleet mr is held, its members stopped — $cf_mr_problem" "$TMP/alerts")"
capture --fleet mr tick
t legacy-tick-again-refused 1 "$RC"
t legacy-tick-alerts-once 1 "$(grep -c . "$TMP/alerts")"
t legacy-tick-again-keeps-it-held "stopped host(#1014)" "$(awk '{print $1, $3}' "$FLEETS/mr/store/intent/mr-tri")"
# An unhire under way is finished by the held tick, as by any (#1028 review
# L-e): idle, the member is stopped and off duty.
export CF_EXTRA_BOXES="mr-tri mr-op mr-un mr-ds"
printf 'mr-un claude builder\nmr-ds claude builder\n' >>"$FLEETS/mr/fleet.roster"
printf 'off-duty 2026-12-01T00:00:00Z dan stopping\n' >"$FLEETS/mr/store/intent/mr-un"
# ...and an operator's stop under way is finished as the operator's (#1028
# review r3): the host's lift never takes it back.
printf 'stopped 2026-12-01T00:00:00Z dan stopping\n' >"$FLEETS/mr/store/intent/mr-ds"
: >"$STATE/calls"
CF_EXEC_OK=1 capture --fleet mr tick
t legacy-tick-finishes-an-unhire "1 off-duty -" "$RC $(awk '{print $1, ($4 == "" ? "-" : $4)}' "$FLEETS/mr/store/intent/mr-un")"
t legacy-tick-unhire-stops-the-box 1 "$(grep -cx 'down mr-un' "$STATE/calls")"
t legacy-tick-finishes-the-operators-stop-as-theirs "1 stopped dan" "$(grep -cx 'down mr-ds' "$STATE/calls") $(awk '{print $1, $3}' "$FLEETS/mr/store/intent/mr-ds")"
# Migrating: refused without --keep, and --keep must be one of them.
capture --fleet mr fleet migrate-repo
t migrate-several-refused-without-keep 1 "$RC"
t migrate-several-names-the-repos 1 "$(grep -cxF 'crew: this fleet works 3 repositories in repos.txt: o/a o/b o/c' <<<"$OUT")"
t migrate-several-refused-writes-nothing 0 "$(grep -c '^FLEET_REPO=o/' "$FLEETS/mr/fleet.conf")"
capture --fleet mr fleet migrate-repo --keep o/z
t migrate-keep-must-be-listed "1 1" "$RC $(grep -cxF 'crew: o/z is not in repos.txt (o/a o/b o/c) — --keep picks one of them' <<<"$OUT")"
# A member with a scope of its own is not widened unawares (#1028 review M1).
mkdir -p "$FLEETS/mr/repos.d" "$FLEETS/mr/notify-repos.d"
printf 'o/a\n' >"$FLEETS/mr/repos.d/mr-tri.txt"
: >"$FLEETS/mr/repos.d/mr-op.txt"
printf 'o/n\n' >"$FLEETS/mr/notify-repos.d/mr-tri.txt"
capture --fleet mr fleet migrate-repo --keep o/b
t migrate-widen-refused 1 "$RC"
t migrate-widen-names-a-narrowed-member 1 "$(grep -cxF '    mr-tri: worked o/a (repos.d) — would work o/b' <<<"$OUT")"
t migrate-widen-names-an-empty-selection 1 "$(grep -cxF '    mr-op: worked nothing (repos.d) — would work o/b' <<<"$OUT")"
t migrate-widen-names-a-notify-selection 1 "$(grep -c '^    mr-tri: notified o/n (notify-repos.d) — would be notified ' <<<"$OUT")"
t migrate-widen-says-how 1 "$(grep -c 'crew --fleet mr fleet migrate-repo --keep o/b --accept-widen$' <<<"$OUT")"
t migrate-widen-refused-writes-nothing "0 yes" "$(grep -c '^FLEET_REPO=o/' "$FLEETS/mr/fleet.conf") $([ -f "$FLEETS/mr/repos.txt" ] && echo yes || echo no)"
# Every target is checked before anything moves (#1028 review L4).
mkdir "$FLEETS/mr/notify-repos.d.pre-1014"
capture --fleet mr fleet migrate-repo --keep o/b --accept-widen
t migrate-taken-target-refused "1 1" "$RC $(grep -c 'notify-repos.d.pre-1014 already exists — .*nothing was changed$' <<<"$OUT")"
t migrate-taken-target-writes-nothing "0 yes yes" "$(grep -c '^FLEET_REPO=o/' "$FLEETS/mr/fleet.conf") $([ -f "$FLEETS/mr/repos.txt" ] && echo yes || echo no) $([ -d "$FLEETS/mr/repos.d" ] && echo yes || echo no)"
rmdir "$FLEETS/mr/notify-repos.d.pre-1014"
# Under the fleet's .config.lock (#1028 review L3): held by another writer,
# the migration waits, then refuses, writing nothing.
OUT="$(flock "$FLEETS/mr/.config.lock" env CREW_CONFIG_LOCK_WAIT_S=0 bash "$CLI" --fleet mr fleet migrate-repo --keep o/b --accept-widen 2>&1)"; RC=$?
t migrate-waits-for-the-lock "1 1" "$RC $(grep -c "holds $FLEETS/mr/.config.lock — nothing written" <<<"$OUT")"
t migrate-locked-out-writes-nothing "0 yes" "$(grep -c '^FLEET_REPO=o/' "$FLEETS/mr/fleet.conf") $([ -f "$FLEETS/mr/repos.txt" ] && echo yes || echo no)"
echo stopped >"$STATE/mr-un.state"; : >"$STATE/exec"
CF_EXEC_OK=1 capture --fleet mr fleet migrate-repo --keep o/b --accept-widen
t migrate-keep-exits-0 0 "$RC"
t migrate-keep-sets-the-key 1 "$(grep -c '^FLEET_REPO=o/b$' "$FLEETS/mr/fleet.conf")"
t migrate-keep-names-the-others 1 "$(grep -c 'each to a fleet of its own .*: o/a o/c$' <<<"$OUT")"
t migrate-keeps-everything-aside "no yes yes yes" "$([ -e "$FLEETS/mr/repos.txt" ] && echo yes || echo no) $([ -f "$FLEETS/mr/repos.txt.pre-1014" ] && echo yes || echo no) $([ -d "$FLEETS/mr/repos.d.pre-1014" ] && echo yes || echo no) $([ -d "$FLEETS/mr/notify-repos.d.pre-1014" ] && echo yes || echo no)"
t migrate-is-journalled 1 "$(grep -c 'registry migrate-repo file=fleet.conf .* entries=o/b added=o/b removed=o/a,o/c$' "$FLEETS/mr/.registry-journal.log")"
t migrate-widening-is-journalled 1 "$(grep -c 'registry migrate-repo:accept-widen file=fleet.conf .* members=mr-op,mr-tri$' "$FLEETS/mr/.registry-journal.log")"
t migrate-lifts-the-hosts-hold no "$([ -e "$FLEETS/mr/store/intent/mr-tri" ] && echo yes || echo no)"
# ...and the running box the hold commented has its crontab live again
# (#1028 review M-a): the resume script run in it, and said.
t migrate-lift-resumes-the-crontab "1 1" "$(grep -c -- '---RESUME_SH---' "$STATE/exec") $(grep -cx '  mr-tri: re-staged, and its crontab is live again' <<<"$OUT")"
# ...re-staged first (#1028 review r3): its box's repos.txt is the fleet's
# one repository before it claims again.
t migrate-lift-restages-before-the-resume "registry-sync RESUME_SH" "$(grep -o 'registry-sync\|---RESUME_SH---' "$STATE/exec" | sed 's/---//g' | uniq | paste -sd' ' -)"
# ...under its duty lock, taken before and let go after (#1028 r11).
t migrate-lift-holds-the-duty-lock "1 1 no" "$(grep -cx 'lock-take mr-tri' "$STATE/calls" | sed 's/^[1-9][0-9]*$/1/') $(grep -cx 'lock-drop mr-tri' "$STATE/calls" | sed 's/^[1-9][0-9]*$/1/') $([ -e "$STATE/mr-tri.held" ] && echo yes || echo no)"
t migrate-keeps-the-operators-stop "stopped dan" "$(awk '{print $1, $3}' "$FLEETS/mr/store/intent/mr-op")"
t migrate-keeps-the-operators-finished-stop "stopped dan" "$(awk '{print $1, $3}' "$FLEETS/mr/store/intent/mr-ds")"
# The hold's alert clears only once no member still owes its re-stage
# (#1028 r7 F8): its stopped and down members owe theirs until they start.
t migrate-withholds-the-settled-alert-while-owed 0 "$(grep -c 'fleet mr: its repository is settled' "$TMP/alerts")"
rm -rf "$FLEETS/mr/store/restage-owed"
# (Each re-staged at the fleet's epoch: one with no record would owe again.)
mkdir -p "$CREW_HOST_STATE_DIR/restage-epoch"
while read -r b _; do echo "mr:$(cat "$FLEETS/mr/store/fleet-repo-epoch")" >"$CREW_HOST_STATE_DIR/restage-epoch/$b"; done < <(awk '!/^#/ && NF' "$FLEETS/mr/fleet.roster")
capture --fleet mr tick
t migrate-clears-the-alert-once-none-owes 1 "$(grep -c 'fleet mr: its repository is settled' "$TMP/alerts")"
capture --fleet mr up --dry-run
t migrated-fleet-runs 0 "$RC"
t migrated-fleet-warns-nothing 0 "$(grep -c 'repos.txt\|repos.d\|names no repository' <<<"$OUT")"
# A FLEET_REPO beside a repos.txt that names anything else is refused, the two
# named, until repos.txt is put aside (#1028 review M2); one that agrees is
# put aside quietly.
capture init --fleet dg --repo o/a
printf 'o/x\no/y\n' >"$FLEETS/dg/repos.txt"
cf_dg_problem="$FLEETS/dg works o/a (FLEET_REPO), but its repos.txt still names o/x o/y — one fleet, one repository (#1014): it does not run until they agree. Put repos.txt aside with: crew --fleet dg fleet migrate-repo --keep o/a"
capture --fleet dg up
t disagreeing-repos-txt-refused "1 1" "$RC $(grep -cxF "crew: up refuses: $cf_dg_problem" <<<"$OUT")"
capture --fleet dg fleet migrate-repo
t disagreeing-migrate-refused "1 1" "$RC $(grep -cF 'repos.txt is put aside only when it agrees' <<<"$OUT")"
t disagreeing-migrate-writes-nothing yes "$([ -f "$FLEETS/dg/repos.txt" ] && echo yes || echo no)"
capture --fleet dg fleet migrate-repo --keep o/x
t disagreeing-keep-is-fleet-repo "1 1" "$RC $(grep -c 'this fleet already works o/a (FLEET_REPO in' <<<"$OUT")"
# The fleet's notify list and a member's are read alike, an inline comment
# and all (#1028 review L-a): a member notified what the fleet is is no
# widening.
printf 'o/n  # the main one\n' >"$FLEETS/dg/notify-repos.txt"
mkdir -p "$FLEETS/dg/notify-repos.d"; printf 'o/n\n' >"$FLEETS/dg/notify-repos.d/dg-m.txt"
capture --fleet dg fleet migrate-repo --keep o/a
t disagreeing-notify-alike-is-no-widening 0 "$(grep -c 'notify-repos.d) — would be notified' <<<"$OUT")"
t disagreeing-keep-puts-it-aside "0 no yes" "$RC $([ -e "$FLEETS/dg/repos.txt" ] && echo yes || echo no) $([ -f "$FLEETS/dg/repos.txt.pre-1014" ] && echo yes || echo no)"
t disagreeing-keep-journals-the-drop 1 "$(grep -c 'entries=o/a added=o/a removed=o/x,o/y$' "$FLEETS/dg/.registry-journal.log")"
capture init --fleet ag --repo o/g
printf 'o/g  # the same\n' >"$FLEETS/ag/repos.txt"
capture --fleet ag up --dry-run
t agreeing-repos-txt-warns-nothing "0 0" "$RC $(grep -c 'repos.txt' <<<"$OUT")"
capture --fleet ag fleet migrate-repo
t agreeing-repos-txt-put-aside "0 yes" "$RC $([ -f "$FLEETS/ag/repos.txt.pre-1014" ] && echo yes || echo no)"
# Scope left behind with no repos.txt is a problem too, put aside the same way.
mkdir -p "$FLEETS/ag/repos.d"
capture --fleet ag up
t scope-leftover-refused "1 1" "$RC $(grep -cxF "crew: up refuses: $FLEETS/ag still holds per-member scope (repos.d), which is no longer read: every member works the fleet's one repository (#1014) — put it aside with: crew --fleet ag fleet migrate-repo" <<<"$OUT")"
capture --fleet ag fleet migrate-repo
t scope-leftover-migrated "0 yes" "$RC $([ -d "$FLEETS/ag/repos.d.pre-1014" ] && echo yes || echo no)"
# One legacy entry: refused until migrated, and the walk migrates it.
capture init --fleet ml
printf 'ml-tri claude triage\n' >>"$FLEETS/ml/fleet.roster"
printf 'o/m  # the one\n' >"$FLEETS/ml/repos.txt"
mkdir -p "$FLEETS/ml/repos.d"; printf 'o/m\n' >"$FLEETS/ml/repos.d/ml-tri.txt"
capture --fleet ml hire ml-tri
t legacy-one-repo-hire-refused "1 1" "$RC $(grep -cxF "crew: hire refuses: $FLEETS/ml still names its repository in repos.txt, which is no longer read: one fleet, one repository, named by FLEET_REPO in fleet.conf (#1014) — move it there with: crew --fleet ml fleet migrate-repo" <<<"$OUT")"
# The maintain walk names a fleet it skips (#1028 review M4).
capture maintain --dry-run
t maintain-walk-names-a-skipped-fleet 1 "$(grep -cxF "maintain: fleet ml skipped — fleet not migrated (repos.txt) — crew --fleet ml fleet migrate-repo" <<<"$OUT")"
printf '# legacy\no/x\no/y\n' >"$FLEETS/one/repos.txt"
# The crew-maintain unit's run (no fleet named) walks every fleet: it is not
# refused for the index's first fleet being unsettled, and a real run names
# what it skips as the dry run does (#1028 review H-a).
mkdir -p "$CREW_HOST_STATE_DIR"
capture init --fleet aa
printf 'o/a\no/x\n' >"$FLEETS/aa/repos.txt"
capture maintain
t maintain-walk-is-not-gated "0 0" "$RC $(grep -c 'refuses' <<<"$OUT")"
t maintain-walk-real-run-names-skipped-fleets "1 1 1" "$(grep -c '^maintain: fleet aa skipped — ' <<<"$OUT") $(grep -c '^maintain: fleet one skipped — ' <<<"$OUT") $(grep -c '^maintain: fleet ml skipped — ' <<<"$OUT")"
rm -rf "$FLEETS/aa"
capture --fleet one maintain
t maintain-named-fleet-is-still-gated "1 1" "$RC $(grep -c '^crew: maintain refuses: ' <<<"$OUT")"
capture fleet migrate-repo
t migrate-walk-visits-every-fleet 1 "$(grep -c "^== fleet ml ($FLEETS/ml)$" <<<"$OUT")"
t migrate-walk-moves-the-one-entry 1 "$(grep -c '^FLEET_REPO=o/m$' "$FLEETS/ml/fleet.conf")"
t migrate-walk-puts-scope-aside 1 "$(grep -c "kept $FLEETS/ml/repos.d as repos.d.pre-1014" <<<"$OUT")"
t migrate-walk-leaves-a-set-key 1 "$(grep -c '^FLEET_REPO=o/one$' "$FLEETS/one/fleet.conf")"
t migrate-walk-refuses-a-disagreeing-repos-txt "1 yes" "$RC $([ -f "$FLEETS/one/repos.txt" ] && echo yes || echo no)"
rm -f "$FLEETS/one/repos.txt"
capture fleet migrate-repo --keep o/b
t migrate-keep-needs-a-fleet 2 "$RC"
capture --fleet ml status
t migrated-one-repo-warns-nothing 0 "$(grep -c 'repos.txt\|repos.d\|names no repository' <<<"$OUT")"
# A running member that cannot be re-staged stays held, its crontab
# commented, and the hold's alert stands; the next passing tick lifts it
# (#1028 review r3). A box that does not answer is never staged blind: its
# duty lock unread, it is taken for a run (#1028 r11).
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES rs-1"
capture init --fleet rs
printf 'rs-1 claude builder\n' >>"$FLEETS/rs/fleet.roster"
printf 'o/r\no/s\n' >"$FLEETS/rs/repos.txt"
printf 'FLEET_FLOOR_ALERT_CHANNEL="%s"\n' "$TMP/alert.sh" >>"$FLEETS/rs/fleet.conf"
capture --fleet rs tick
: >"$STATE/exec"
capture --fleet rs fleet migrate-repo --keep o/r
t restage-failed-keeps-the-hold "0 stopped host(#1014) 1 0" "$RC $(awk '{print $1, $3}' "$FLEETS/rs/store/intent/rs-1") $(grep -c '^  rs-1: its duty lock could not be read — its crontab commented; not re-staged under a run that may be going$' <<<"$OUT") $(grep -c -- '---RESUME_SH---' "$STATE/exec")"
t restage-failed-keeps-the-alert 0 "$(grep -c 'fleet rs: its repository is settled' "$TMP/alerts")"
CF_EXEC_OK=1 capture --fleet rs tick
t restage-next-tick-lifts-the-hold "no 1 1" "$([ -e "$FLEETS/rs/store/intent/rs-1" ] && echo yes || echo no) $(grep -c -- '---RESUME_SH---' "$STATE/exec") $(grep -c 'fleet rs: its repository is settled' "$TMP/alerts")"
rm -rf "$FLEETS/rs"
# NO MEMBER GOES BACK ON DUTY UNRE-STAGED (#1028 review r4). A kept member
# the next tick drains stays the host's (its stop keeps its actor); once its
# box is down the lift owes it a re-stage, which the tick's start makes
# before any duty.
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES f1 g1 g2 h1"
# Every other box down meanwhile, so the host has room to start these.
mkdir -p "$TMP/states-saved"; cp -p "$STATE"/*.state "$TMP/states-saved/" 2>/dev/null || true
for cf_b in alpha beta floor1 $CF_EXTRA_BOXES; do
  case "$cf_b" in f1|g1|g2|h1|t-*|p-*) ;; *) echo stopped >"$STATE/$cf_b.state" ;; esac
done
capture init --fleet fx
printf 'f1 claude triage\n' >>"$FLEETS/fx/fleet.roster"
printf 'o/a\no/b\n' >"$FLEETS/fx/repos.txt"
printf 'FLEET_FLOOR_ALERT_CHANNEL="%s"\n' "$TMP/alert.sh" >>"$FLEETS/fx/fleet.conf"
cf_fi="$FLEETS/fx/store/intent/f1"
capture --fleet fx tick
echo fail >"$STATE/f1.rs"
CF_EXEC_OK=1 capture --fleet fx fleet migrate-repo --keep o/b
t restage-kept-member-is-held "stopped host(#1014)" "$(awk '{print $1, $3}' "$cf_fi")"
: >"$STATE/calls"
CF_EXEC_OK=1 capture --fleet fx tick
t restage-kept-member-drained-stays-the-hosts "1 stopped host(#1014)" "$(grep -cx 'down f1' "$STATE/calls") $(awk '{print $1, $3}' "$cf_fi")"
t restage-kept-member-drained-no-settled-alert 0 "$(grep -c 'fleet fx: its repository is settled' "$TMP/alerts")"
echo stopped >"$STATE/f1.state"; rm -f "$STATE/f1.rs"; : >"$STATE/exec"
# (No back-off for this tick: the lift's failure above timed one, #1028 r8 C.)
CF_EXEC_OK=1 CREW_RESTAGE_TICK_S=0 capture --fleet fx tick
t restage-down-member-lifted-with-a-restage-owed 1 "$(grep -cx '  f1: on duty again; its box is down, and is re-staged with the fleet'"'"'s repository when it next starts' <<<"$OUT")"
t restage-owed-is-made-at-its-start "no no 1 1" "$([ -e "$cf_fi" ] && echo yes || echo no) $([ -e "$FLEETS/fx/store/restage-owed/f1" ] && echo yes || echo no) $(grep -c registry-sync "$STATE/exec") $(grep -c '^  f1: re-staged with its fleet'"'"'s repository — the re-stage it owed is done$' <<<"$OUT")"
rm -rf "$FLEETS/fx"
# A running member whose box's veto LEFT UNCHANGED its repos.txt, or an old
# box with no registry-sync.sh, is not re-staged: held, said why.
capture init --fleet gx
printf 'g1 claude triage\ng2 claude triage\n' >>"$FLEETS/gx/fleet.roster"
printf 'o/a\no/b\n' >"$FLEETS/gx/repos.txt"
printf 'FLEET_FLOOR_ALERT_CHANNEL="%s"\n' "$TMP/alert.sh" >>"$FLEETS/gx/fleet.conf"
capture --fleet gx tick
echo veto >"$STATE/g1.rs"; echo nosync >"$STATE/g2.rs"; : >"$STATE/exec"
CF_EXEC_OK=1 capture --fleet gx fleet migrate-repo --keep o/b
t restage-veto-keeps-the-hold "stopped host(#1014) 1" "$(awk '{print $1, $3}' "$FLEETS/gx/store/intent/g1") $(grep -c "^  g1: its box's ~/duty/repos.txt was changed in the box, so the fleet's repository was LEFT UNCHANGED there — fix that file, or reset its box (crew reset g1), then crew start g1, which re-stages$" <<<"$OUT")"
t restage-no-registry-sync-keeps-the-hold "stopped host(#1014) 1" "$(awk '{print $1, $3}' "$FLEETS/gx/store/intent/g2") $(grep -c '^  g2: still held — it could not be re-staged' <<<"$OUT")"
t restage-veto-resumes-nothing 0 "$(grep -c -- '---RESUME_SH---' "$STATE/exec")"
echo stopped >"$STATE/g1.state"; echo stopped >"$STATE/g2.state"
rm -rf "$FLEETS/gx"
# A down member whose start cannot re-stage it is stopped again, held, and
# said; it stays held until the operator starts it, as it is.
capture init --fleet hx
printf 'h1 claude triage\n' >>"$FLEETS/hx/fleet.roster"
printf 'o/a\no/b\n' >"$FLEETS/hx/repos.txt"
printf 'FLEET_FLOOR_ALERT_CHANNEL="%s"\n' "$TMP/alert.sh" >>"$FLEETS/hx/fleet.conf"
cf_hi="$FLEETS/hx/store/intent/h1"
capture --fleet hx tick
echo stopped >"$STATE/h1.state"
CF_EXEC_OK=1 capture --fleet hx fleet migrate-repo --keep o/b
t restage-down-member-owes-it "no owed" "$([ -e "$cf_hi" ] && echo yes || echo no) $(head -1 "$FLEETS/hx/store/restage-owed/h1")"
echo veto >"$STATE/h1.rs"; : >"$STATE/calls"
CF_EXEC_OK=1 capture --fleet hx tick
t restage-failed-start-holds-it-again "stopped host(#1014) failed 1 stopped" "$(awk '{print $1, $3}' "$cf_hi") $(head -1 "$FLEETS/hx/store/restage-owed/h1") $(grep -c '^  h1: held — it could not be re-staged' <<<"$OUT") $(grep -c '^down h1$' "$STATE/calls" | sed 's/^[1-9][0-9]*$/stopped/')"
t restage-failed-start-alerts 1 "$(grep -c 'fleet hx: h1 is held — it could not be re-staged' "$TMP/alerts")"
echo stopped >"$STATE/h1.state"; cf_settled="$(grep -c 'fleet hx: its repository is settled' "$TMP/alerts")"
CF_EXEC_OK=1 capture --fleet hx tick
t restage-failed-start-stays-held "stopped host(#1014) 1 $cf_settled" "$(awk '{print $1, $3}' "$cf_hi") $(grep -c '^  h1: still held — its last start could not re-stage it' <<<"$OUT") $(grep -c 'fleet hx: its repository is settled' "$TMP/alerts")"
CF_EXEC_OK=1 capture --fleet hx start h1
t restage-operators-start-goes-ahead "0 no no 1" "$RC $([ -e "$cf_hi" ] && echo yes || echo no) $([ -e "$FLEETS/hx/store/restage-owed/h1" ] && echo yes || echo no) $(grep -c '^  h1: started as it is, by the operator' <<<"$OUT")"
echo stopped >"$STATE/h1.state"
rm -rf "$FLEETS/hx"
# THE ONE GATE (#1028 review r5): every path that puts a member on duty,
# resumes its crontab or starts its box refuses one that owes a re-stage it
# cannot make — held by the host, "failed" and its reason recorded, its box
# down, its crontab never resumed, no duty launched.
# (A failure that will not pass: the box's own veto. One that may pass is
# the table after this one.)
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES t-up t-rs t-re t-ad t-wk t-rp"
capture init --fleet tb --repo o/t
printf 't-up claude triage\nt-rs claude triage\nt-re claude triage\nt-ad claude triage\nt-wk claude triage\nt-rp claude triage\n' >>"$FLEETS/tb/fleet.roster"
printf 'FLEET_MAX_RUNNING=9\n' >>"$FLEETS/tb/fleet.conf"
export CF_DOWN_RECORDS=1
mkdir -p "$FLEETS/tb/store/restage-owed"
for cf_b in t-up t-rs t-re t-ad t-wk t-rp; do echo owed >"$FLEETS/tb/store/restage-owed/$cf_b"; echo veto >"$STATE/$cf_b.rs"; done
echo stopped >"$STATE/t-up.state"; echo stopped >"$STATE/t-ad.state"
# t-rp: paused by the operator, frozen — its resume goes through the gate
# too (#1028 r7 F2), and a hold keeps the operator's pause (F4).
mkdir -p "$FLEETS/tb/store/intent"; printf 'paused 2026-12-01T00:00:00Z dan\n' >"$FLEETS/tb/store/intent/t-rp"
echo frozen >"$STATE/t-rp.state"
: >"$STATE/exec"; : >"$STATE/calls"
CF_EXEC_OK=1 capture --fleet tb up t-up
cf_up_out="$OUT"
CF_EXEC_OK=1 capture --fleet tb restart t-rs
CF_EXEC_OK=1 capture --fleet tb resume t-re
CF_EXEC_OK=1 capture --fleet tb resume t-rp
t gate-paused-resume-held-keeps-the-pause "1 paused dan failed 1 1" "$RC $(awk '{print $1, $3}' "$FLEETS/tb/store/intent/t-rp") $(head -1 "$FLEETS/tb/store/restage-owed/t-rp") $(grep -c '^exec t-rp' "$STATE/calls" | sed 's/^[1-9][0-9]*$/1/') $(grep -cx 'down t-rp' "$STATE/calls" | sed 's/^[1-9][0-9]*$/1/')"
# ...and its next resume says why, keeping the pause (#1028 r8 D).
CF_EXEC_OK=1 capture --fleet tb resume t-rp
t gate-paused-resume-again-says-why "1 1 paused" "$RC $(grep -c "^  t-rp: paused, and its box is down: its re-stage with the fleet's repository failed (.*) — fix that, then crew start t-rp$" <<<"$OUT") $(awk '{print $1}' "$FLEETS/tb/store/intent/t-rp")"
CF_EXEC_OK=1 CREW_HOST_CPUS=32 CREW_HOST_MEM_BYTES=$((64*1024*1024*1024)) CREW_HOST_MEM_AVAILABLE_BYTES=$((60*1024*1024*1024)) capture --fleet tb tick
while read -r cf_b cf_path; do
  t "gate-$cf_path-refuses-an-owed-member" "stopped host(#1014) failed 1" \
    "$(awk '{print $1, $3}' "$FLEETS/tb/store/intent/$cf_b" 2>&1) $(head -1 "$FLEETS/tb/store/restage-owed/$cf_b") $(grep -cx "down $cf_b" "$STATE/calls" | sed 's/^[1-9][0-9]*$/1/')"
done <<'PATHS'
t-up up
t-rs restart
t-re resume
t-ad admit
t-wk woke-running
PATHS
t gate-no-crontab-resumed 0 "$(grep -c -- '---RESUME_SH---' "$STATE/exec")"
t gate-no-duty-launched 0 "$(grep -c 'wake-reason' "$STATE/exec")"
t gate-failed-admit-not-counted-started 1 "$(grep -c '^host: started 0,' <<<"$OUT")"
t gate-failed-wake-not-counted-woke 1 "$(grep -c '^tick: started [0-9]*, woke 0,' <<<"$OUT")"
# crew up does not go on to hire a member its gate held (#1028 r7, MD).
t gate-up-goes-no-further "1 0" "$(grep -c '^  t-up: held — ' <<<"$cf_up_out") $(awk '/^ALERT: fleet tb: t-up is held/{f=1; next} /^auth:/{f=0} f && NF' <<<"$cf_up_out" | grep -c .)"
unset CF_DOWN_RECORDS
capture --fleet tb status
t gate-status-says-why 1 "$(grep -c 't-ad .*held by the host: not re-staged with its fleet'"'"'s repository — its box'"'"'s ~/duty/repos.txt was changed' <<<"$OUT")"
rm -rf "$FLEETS/tb"
# A failure that may pass (the sync failed, #1028 r7 F1): no hold. Each path
# leaves the member on duty, its box down, its crontab never resumed, still
# owed with the count of failures — the next start tries again.
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES u-up u-rs u-ad"
capture init --fleet tc --repo o/u
printf 'u-up claude triage\nu-rs claude triage\nu-ad claude triage\n' >>"$FLEETS/tc/fleet.roster"
printf 'FLEET_MAX_RUNNING=9\n' >>"$FLEETS/tc/fleet.conf"
export CF_DOWN_RECORDS=1
mkdir -p "$FLEETS/tc/store/restage-owed"
for cf_b in u-up u-rs u-ad; do echo owed >"$FLEETS/tc/store/restage-owed/$cf_b"; echo fail >"$STATE/$cf_b.rs"; done
echo stopped >"$STATE/u-up.state"; echo stopped >"$STATE/u-ad.state"
: >"$STATE/exec"; : >"$STATE/calls"
CF_EXEC_OK=1 capture --fleet tc up u-up
CF_EXEC_OK=1 capture --fleet tc restart u-rs
t gate-transient-restart-not-held "1 1" "$RC $(grep -c '^  u-rs: not started this time — it could not be re-staged' <<<"$OUT")"
cf_tc_counts="$(sed -n 3p "$FLEETS/tc/store/restage-owed/u-up") $(sed -n 3p "$FLEETS/tc/store/restage-owed/u-rs")"
CF_EXEC_OK=1 CREW_HOST_CPUS=32 CREW_HOST_MEM_BYTES=$((64*1024*1024*1024)) CREW_HOST_MEM_AVAILABLE_BYTES=$((60*1024*1024*1024)) capture --fleet tc tick
# (Counted before the tick, which may try the up and restart ones again.)
t gate-transient-counts-one-each "1 1" "$cf_tc_counts"
for cf_b in u-up u-rs u-ad; do
  t "gate-transient-$cf_b-stays-owed-on-duty" "no owed 1" \
    "$([ -e "$FLEETS/tc/store/intent/$cf_b" ] && echo yes || echo no) $(head -1 "$FLEETS/tc/store/restage-owed/$cf_b") $(grep -cx "down $cf_b" "$STATE/calls" | sed 's/^[1-9][0-9]*$/1/')"
done
t gate-transient-backs-off-the-admit 1 "$(grep -c '^  u-up: not started — its re-stage failed 1 time(s) in a row; tried again from ' <<<"$OUT")"
t gate-transient-no-crontab-resumed 0 "$(grep -c -- '---RESUME_SH---' "$STATE/exec")"
t gate-transient-no-alert-yet 0 "$(grep -c 'fleet tc: .* could not be re-staged' "$TMP/alerts")"
capture --fleet tc status
t gate-transient-in-status 1 "$(grep -c "^  u-up: re-stage owed — failed [0-9]* time(s) in a row: its fleet definition could not be re-staged" <<<"$OUT")"
unset CF_DOWN_RECORDS
rm -rf "$FLEETS/tc"
# A duty may be running when its wake's re-stage fails (#1028 r7 F6): its
# crontab commented, it is left to finish — not taken down under it — and
# the host's stop is the graceful one, the tick stopping it once idle.
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES w-1"
capture init --fleet tw --repo o/w
printf 'w-1 claude triage\n' >>"$FLEETS/tw/fleet.roster"
mkdir -p "$FLEETS/tw/store/restage-owed"; echo owed >"$FLEETS/tw/store/restage-owed/w-1"
echo veto >"$STATE/w-1.rs"; : >"$STATE/w-1.busy"; rm -f "$STATE/w-1.state"
: >"$STATE/exec"; : >"$STATE/calls"
CF_EXEC_OK=1 CF_DOWN_RECORDS=1 capture --fleet tw tick
# (#1028 r10 F2: the run is left to finish, crontab commented, ungated —
# the lift gates it once idle, and a veto then holds it, stopped.)
t gate-busy-waits-for-the-run "0 1 0 owed" "$(grep -cx 'down w-1' "$STATE/calls") $(grep -c -- '---PAUSE_SH---' "$STATE/exec" | sed 's/^[1-9][0-9]*$/1/') $(grep -c registry-sync "$STATE/exec") $(head -1 "$FLEETS/tw/store/restage-owed/w-1")"
rm -f "$STATE/w-1.busy"
CF_EXEC_OK=1 CF_DOWN_RECORDS=1 capture --fleet tw tick
t gate-hold-not-blocked-by-the-lifts-own-lock 0 "$(grep -c '^  w-1: a duty is running: it finishes' <<<"$OUT")"
t gate-busy-hold-drains-gracefully "1 stopped host(#1014) failed" "$(grep -cx 'down w-1' "$STATE/calls" | sed 's/^[1-9][0-9]*$/1/') $(awk '{print $1, $3}' "$FLEETS/tw/store/intent/w-1") $(head -1 "$FLEETS/tw/store/restage-owed/w-1")"
rm -f "$STATE/w-1.busy" "$STATE/w-1.rs"; echo stopped >"$STATE/w-1.state"
rm -rf "$FLEETS/tw"
# The lift marks each member it lets go owed BEFORE its hold is cleared
# (#1028 r7, ME): one the host held, down, with no debt yet, owes one.
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES m-1"
capture init --fleet me --repo o/m
printf 'm-1 claude builder\n' >>"$FLEETS/me/fleet.roster"
echo stopped >"$STATE/m-1.state"
mkdir -p "$FLEETS/me/store/intent"; printf 'stopped 2026-12-01T00:00:00Z host(#1014)\n' >"$FLEETS/me/store/intent/m-1"
capture --fleet me tick
t lift-marks-the-held-owed "no owed" "$([ -e "$FLEETS/me/store/intent/m-1" ] && echo yes || echo no) $(head -1 "$FLEETS/me/store/restage-owed/m-1" 2>/dev/null)"
rm -rf "$FLEETS/me"
# A migrate that moves nothing changes nothing (#1028 r8 A): no epoch, no
# debt, however often it runs; one that sets repos.txt aside raises it once.
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES a-1"
capture init --fleet na --repo o/a
printf 'a-1 claude triage\n' >>"$FLEETS/na/fleet.roster"
capture --fleet na fleet migrate-repo
capture --fleet na fleet migrate-repo
t migrate-nothing-to-move-changes-nothing "0 1 none none" "$RC $(grep -c '^FLEET_REPO=o/a already — nothing to move$' <<<"$OUT") $(cat "$FLEETS/na/store/fleet-repo-epoch" 2>/dev/null || echo none) $(find "$FLEETS/na/store/restage-owed" -type f 2>/dev/null | wc -l | sed 's/^ *0$/none/')"
printf 'o/a\n' >"$FLEETS/na/repos.txt"
capture --fleet na fleet migrate-repo
t migrate-setting-repos-txt-aside-raises-it "1 owed" "$(cat "$FLEETS/na/store/fleet-repo-epoch" 2>/dev/null) $(head -1 "$FLEETS/na/store/restage-owed/a-1" 2>/dev/null)"
# The epoch is monotonic across a corrupt file (#1028 r8 G): the next one is
# above every epoch a record or a checkpoint of the fleet names.
printf 'garbage\n' >"$FLEETS/na/store/fleet-repo-epoch"
mkdir -p "$CREW_HOST_STATE_DIR/restage-epoch"; printf 'na:4\n' >"$CREW_HOST_STATE_DIR/restage-epoch/a-1"
printf 'o/a\n' >"$FLEETS/na/repos.txt"; rm -f "$FLEETS/na/repos.txt.pre-1014"
capture --fleet na fleet migrate-repo
t migrate-epoch-above-every-trace 5 "$(cat "$FLEETS/na/store/fleet-repo-epoch")"
rm -f "$CREW_HOST_STATE_DIR/restage-epoch/a-1"
rm -rf "$FLEETS/na"
# A member moved here from another fleet (a roster edit, #1028 r8 J): its
# record names that fleet, so at its next start it owes a re-stage, made
# and recorded as this fleet's.
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES j-1"
capture init --fleet jx --repo o/j
printf 'j-1 claude triage\n' >>"$FLEETS/jx/fleet.roster"
mkdir -p "$FLEETS/jx/store"; echo 2 >"$FLEETS/jx/store/fleet-repo-epoch"
mkdir -p "$CREW_HOST_STATE_DIR/restage-epoch"; printf 'other:7\n' >"$CREW_HOST_STATE_DIR/restage-epoch/j-1"
echo stopped >"$STATE/j-1.state"; : >"$STATE/exec"
CF_EXEC_OK=1 capture --fleet jx start j-1
t moved-member-restaged-here "1 1 jx:2" "$(grep -c registry-sync "$STATE/exec") $(grep -c "^  j-1: re-staged with its fleet's repository — the re-stage it owed is done$" <<<"$OUT") $(cat "$CREW_HOST_STATE_DIR/restage-epoch/j-1")"
echo stopped >"$STATE/j-1.state"; rm -f "$CREW_HOST_STATE_DIR/restage-epoch/j-1"
rm -rf "$FLEETS/jx"
# A vetoed member the host holds stays held (#1028 r8 B): the lift keeps it
# "failed" — not let go to be admitted and held again, alerting each time —
# and makes no re-stage under a duty that is still running.
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES b-1"
capture init --fleet bx --repo o/b
printf 'b-1 claude triage\n' >>"$FLEETS/bx/fleet.roster"
printf 'FLEET_FLOOR_ALERT_CHANNEL="%s"\n' "$TMP/alert.sh" >>"$FLEETS/bx/fleet.conf"
mkdir -p "$FLEETS/bx/store/restage-owed"; echo 1 >"$FLEETS/bx/store/fleet-repo-epoch"; echo owed >"$FLEETS/bx/store/restage-owed/b-1"
echo veto >"$STATE/b-1.rs"; : >"$STATE/b-1.busy"; rm -f "$STATE/b-1.state"
export CF_DOWN_RECORDS=1
: >"$STATE/exec"
CF_EXEC_OK=1 capture --fleet bx resume b-1
cf_bx_syncs="$(grep -c registry-sync "$STATE/exec")"
CF_EXEC_OK=1 capture --fleet bx tick
t lift-waits-for-the-run "failed $cf_bx_syncs" "$(head -1 "$FLEETS/bx/store/restage-owed/b-1") $(grep -c registry-sync "$STATE/exec")"
rm -f "$STATE/b-1.busy"
for _ in 1 2 3; do CF_EXEC_OK=1 CREW_HOST_CPUS=32 CREW_HOST_MEM_BYTES=$((64*1024*1024*1024)) CREW_HOST_MEM_AVAILABLE_BYTES=$((60*1024*1024*1024)) capture --fleet bx tick; done
t lift-keeps-a-veto-failed "failed stopped host(#1014) stopped" "$(head -1 "$FLEETS/bx/store/restage-owed/b-1") $(awk '{print $1, $3}' "$FLEETS/bx/store/intent/b-1") $(cat "$STATE/b-1.state")"
t lift-veto-alerts-once 1 "$(grep -c 'fleet bx: b-1 is held' "$TMP/alerts")"
unset CF_DOWN_RECORDS
rm -f "$STATE/b-1.rs"; rm -rf "$FLEETS/bx"
# crew hire records the epoch its strict stage took (#1028 r8 F), so the
# member's next cut carries it.
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES k-2"
capture init --fleet kf --repo o/k
printf 'k-2 claude triage\n' >>"$FLEETS/kf/fleet.roster"
mkdir -p "$FLEETS/kf/store/intent"; echo 3 >"$FLEETS/kf/store/fleet-repo-epoch"
printf 'off-duty 2026-12-01T00:00:00Z dan\n' >"$FLEETS/kf/store/intent/k-2"; echo stopped >"$STATE/k-2.state"
CF_EXEC_OK=1 CF_RIG_OK=1 CREW_HOST_CPUS=32 CREW_HOST_MEM_BYTES=$((64*1024*1024*1024)) CREW_HOST_MEM_AVAILABLE_BYTES=$((60*1024*1024*1024)) capture --fleet kf hire k-2
t hire-records-the-epoch kf:3 "$(cat "$CREW_HOST_STATE_DIR/restage-epoch/k-2" 2>/dev/null)"
# ...and off duty it keeps none (#1028 r9 2): its next hire stages it afresh.
rm -f "$STATE/k-2.state"
CF_EXEC_OK=1 CF_DOWN_RECORDS=1 capture --fleet kf unhire k-2
t unhire-forgets-the-epoch "off-duty no" "$(awk '{print $1}' "$FLEETS/kf/store/intent/k-2") $([ -e "$CREW_HOST_STATE_DIR/restage-epoch/k-2" ] && echo yes || echo no)"
echo stopped >"$STATE/k-2.state"; rm -f "$CREW_HOST_STATE_DIR/restage-epoch/k-2"
rm -rf "$FLEETS/kf"
# A migrate meets an on-duty member mid-run (#1028 r9 1): its crontab is
# commented at once, so the run is its last on the old staging; the ticks
# leave it to finish, and once it is idle the tick's lift re-stages it in
# place, through the gate, its crontab live again.
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES p-1"
capture init --fleet pb
printf 'p-1 claude builder\n' >>"$FLEETS/pb/fleet.roster"
printf 'o/p\n' >"$FLEETS/pb/repos.txt"
rm -f "$STATE/p-1.state"; : >"$STATE/p-1.busy"; : >"$STATE/exec"
CF_EXEC_OK=1 capture --fleet pb fleet migrate-repo
t migrate-busy-member-crontab-commented "0 1 1 owed 0" "$RC $(grep -c -- '---PAUSE_SH---' "$STATE/exec" | sed 's/^[1-9][0-9]*$/1/') $(grep -c '^  p-1: a duty is running — it finishes, its crontab commented' <<<"$OUT") $(head -1 "$FLEETS/pb/store/restage-owed/p-1") $(grep -c registry-sync "$STATE/exec")"
CF_EXEC_OK=1 capture --fleet pb tick
t tick-busy-owed-waits-for-the-run "owed 0 1" "$(head -1 "$FLEETS/pb/store/restage-owed/p-1") $(grep -c registry-sync "$STATE/exec") $(grep -c '^  p-1: owes a re-stage — its crontab commented; re-staged once the run it is in ends$' <<<"$OUT")"
rm -f "$STATE/p-1.busy"; : >"$STATE/exec"; : >"$STATE/calls"
CF_EXEC_OK=1 capture --fleet pb tick
# Its duty lock taken across the re-stage, and let go after (#1028 r11).
t tick-in-place-takes-and-drops-the-lock "1 1 no" "$(grep -cx 'lock-take p-1' "$STATE/calls") $(grep -cx 'lock-drop p-1' "$STATE/calls") $([ -e "$STATE/p-1.held" ] && echo yes || echo no)"
# ...let go at once, the next thing done in the box after its crontab is
# live again — not held through the rest of the tick.
t tick-in-place-drops-the-lock-at-once 1 "$(awk 'BEGIN{RS="\n---\n"} /^p-1 / {if (r) {print (/mine=0/ ? 1 : 0); exit} if (/---RESUME_SH---/) r=1}' "$STATE/exec")"
t tick-idle-owed-restaged-in-place "no 1 1 pb:1" "$([ -e "$FLEETS/pb/store/restage-owed/p-1" ] && echo yes || echo no) $(grep -o 'registry-sync\|---RESUME_SH---' "$STATE/exec" | sed 's/---//g' | uniq | paste -sd' ' - | grep -c '^registry-sync RESUME_SH$') $(grep -c "^  p-1: re-staged with its fleet's repository — the re-stage it owed is done$" <<<"$OUT") $(cat "$CREW_HOST_STATE_DIR/restage-epoch/p-1")"
rm -f "$CREW_HOST_STATE_DIR/restage-epoch/p-1"; echo stopped >"$STATE/p-1.state"
rm -rf "$FLEETS/pb"
# A paused member whose resume's re-stage fails but may pass (#1028 r9 4):
# the pause is kept — not read as a lost freeze — its box down, and its next
# resume says so and tries again.
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES q-1"
capture init --fleet pq --repo o/q
printf 'q-1 claude builder\n' >>"$FLEETS/pq/fleet.roster"
mkdir -p "$FLEETS/pq/store/restage-owed" "$FLEETS/pq/store/intent"; echo 1 >"$FLEETS/pq/store/fleet-repo-epoch"; echo owed >"$FLEETS/pq/store/restage-owed/q-1"
printf 'paused 2026-12-01T00:00:00Z dan\n' >"$FLEETS/pq/store/intent/q-1"; echo frozen >"$STATE/q-1.state"; echo fail >"$STATE/q-1.rs"
export CF_DOWN_RECORDS=1
CF_EXEC_OK=1 capture --fleet pq resume q-1
CF_EXEC_OK=1 capture --fleet pq tick
t paused-transient-keeps-the-pause "paused stopped 1" "$(awk '{print $1}' "$FLEETS/pq/store/intent/q-1") $(cat "$STATE/q-1.state") $(grep -c "^  q-1: paused, its box down: its re-stage with the fleet's repository failed this time (.*) — crew resume q-1 tries it again$" <<<"$OUT")"
# ...a retry that a veto fails says what the veto asks (#1028 r10 F4): fix
# it, then crew start — not "crew resume tries again", which would refuse.
echo veto >"$STATE/q-1.rs"; echo stopped >"$STATE/q-1.state"
CF_EXEC_OK=1 capture --fleet pq resume q-1
t paused-retry-vetoed-says-start "1 1 paused" "$RC $(grep -c '^  q-1: still paused, its box down — fix that, then crew start q-1$' <<<"$OUT") $(awk '{print $1}' "$FLEETS/pq/store/intent/q-1")"
printf 'owed\nthe sync failed\n1\n0\n' >"$FLEETS/pq/store/restage-owed/q-1"; echo stopped >"$STATE/q-1.state"
rm -f "$STATE/q-1.rs"
CF_EXEC_OK=1 capture --fleet pq resume q-1
t paused-transient-resume-retries "0 1 no no" "$RC $(grep -c '^  q-1: paused, and its box is down: its last re-stage with the fleet.s repository failed (.*); its session did not survive — starting it again, re-staged$' <<<"$OUT") $([ -e "$FLEETS/pq/store/intent/q-1" ] && echo yes || echo no) $([ -e "$FLEETS/pq/store/restage-owed/q-1" ] && echo yes || echo no)"
# The tick takes down a paused box whose re-stage failed, once idle (r8 D).
printf 'paused 2026-12-01T00:00:00Z dan\n' >"$FLEETS/pq/store/intent/q-1"; rm -f "$STATE/q-1.state"
printf 'owed\nthe sync failed\n1\n%s\n' "$(date +%s)" >"$FLEETS/pq/store/restage-owed/q-1"
: >"$STATE/calls"
CF_EXEC_OK=1 capture --fleet pq tick
t paused-failed-restage-taken-down-idle "1 1 paused" "$(grep -cx 'down q-1' "$STATE/calls" | sed 's/^[1-9][0-9]*$/1/') $(grep -c '^  q-1: paused, its re-stage failed — drained and stopped' <<<"$OUT") $(awk '{print $1}' "$FLEETS/pq/store/intent/q-1")"
unset CF_DOWN_RECORDS
rm -f "$CREW_HOST_STATE_DIR/restage-epoch/q-1"; echo stopped >"$STATE/q-1.state"
rm -rf "$FLEETS/pq"
# The may-pass alert is said once a day at most (#1028 r8 C): the third
# failure in a row alerts, the fourth the same day does not, and one a day
# later does again.
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES r-1"
capture init --fleet ra --repo o/r
printf 'r-1 claude builder\n' >>"$FLEETS/ra/fleet.roster"
printf 'FLEET_FLOOR_ALERT_CHANNEL="%s"\n' "$TMP/alert.sh" >>"$FLEETS/ra/fleet.conf"
mkdir -p "$FLEETS/ra/store/restage-owed"; echo 1 >"$FLEETS/ra/store/fleet-repo-epoch"
printf 'owed\nthe sync failed\n2\n1\n' >"$FLEETS/ra/store/restage-owed/r-1"; echo fail >"$STATE/r-1.rs"
cf_ra_alerts() { grep -c 'fleet ra: r-1 could not be re-staged' "$TMP/alerts"; }
cf_ra_n=()
for cf_i in 1 2 3; do
  [ "$cf_i" -ne 3 ] || { mkdir -p "$FLEETS/ra/store/restage-alerted"; echo 1 >"$FLEETS/ra/store/restage-alerted/r-1"; }
  rm -f "$STATE/r-1.state"
  CF_EXEC_OK=1 CF_DOWN_RECORDS=1 capture --fleet ra restart r-1
  cf_ra_n+=("$(cf_ra_alerts)")
done
t restage-alert-once-a-day "1 1 2" "${cf_ra_n[*]}"
rm -f "$STATE/r-1.rs"; echo stopped >"$STATE/r-1.state"
rm -rf "$FLEETS/ra"
# A member that owes nothing, whose guest does not answer at its start, is
# left as on main (#1028 r8 I): not taken down.
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES n-2"
capture init --fleet nv --repo o/n
printf 'n-2 claude triage\n' >>"$FLEETS/nv/fleet.roster"
printf 'HOST_TICK_READY_S=1\n' >>"$FLEETS/nv/fleet.conf"
mkdir -p "$FLEETS/nv/store/intent"; printf 'stopped 2026-12-01T00:00:00Z dan\n' >"$FLEETS/nv/store/intent/n-2"
echo stopped >"$STATE/n-2.state"; : >"$STATE/calls"
CF_DOWN_RECORDS=1 capture --fleet nv start n-2
t start-unanswering-not-owed-left-up "1 0" "$(grep -c '^  n-2: started, but its guest did not answer within 1s$' <<<"$OUT") $(grep -cx 'down n-2' "$STATE/calls")"
echo stopped >"$STATE/n-2.state"
rm -rf "$FLEETS/nv"
# A member moved in from a fleet that never migrated carries no record: on
# a migrated fleet that owes a re-stage (#1028 r9 3a), marked by the tick so
# the floor reads it too (3b); a fleet that never migrated owes nothing.
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES v-1"
capture init --fleet vm --repo o/v
printf 'v-1 claude triage\n' >>"$FLEETS/vm/fleet.roster"
echo stopped >"$STATE/v-1.state"; rm -f "$CREW_HOST_STATE_DIR/restage-epoch/v-1"
capture --fleet vm tick
cf_vm_before="$([ -e "$FLEETS/vm/store/restage-owed/v-1" ] && echo yes || echo no)"
mkdir -p "$FLEETS/vm/store"; echo 2 >"$FLEETS/vm/store/fleet-repo-epoch"
capture --fleet vm tick
t moved-in-without-a-record-owes "no owed" "$cf_vm_before $(head -1 "$FLEETS/vm/store/restage-owed/v-1" 2>/dev/null)"
# ...as one whose record is older than the fleet's epoch.
rm -rf "$FLEETS/vm/store/restage-owed"; mkdir -p "$CREW_HOST_STATE_DIR/restage-epoch"; echo vm:1 >"$CREW_HOST_STATE_DIR/restage-epoch/v-1"
capture --fleet vm tick
t older-record-owes owed "$(head -1 "$FLEETS/vm/store/restage-owed/v-1" 2>/dev/null)"
rm -rf "$FLEETS/vm/store/restage-owed"; echo vm:2 >"$CREW_HOST_STATE_DIR/restage-epoch/v-1"
capture --fleet vm tick
t current-record-owes-nothing no "$([ -e "$FLEETS/vm/store/restage-owed/v-1" ] && echo yes || echo no)"
# A corrupt epoch file is repaired by the next migrate-repo, even with
# nothing to move (#1028 r9 2): above every epoch a record names.
printf 'garbage\n' >"$FLEETS/vm/store/fleet-repo-epoch"
capture --fleet vm fleet migrate-repo
t migrate-repairs-a-corrupt-epoch "0 3 1" "$RC $(cat "$FLEETS/vm/store/fleet-repo-epoch") $(grep -c '^its repository epoch could not be read — rewritten as 3$' <<<"$OUT")"
rm -f "$CREW_HOST_STATE_DIR/restage-epoch/v-1"
rm -rf "$FLEETS/vm"
# The lift and the hold run under the host maintenance lock (#1028 r10 F1):
# held by another job, the tick skips them too — "no box was touched" is
# true — and a later tick does them.
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES l-1"
capture init --fleet lk --repo o/l
printf 'l-1 claude builder\n' >>"$FLEETS/lk/fleet.roster"
mkdir -p "$FLEETS/lk/store/restage-owed" "$CREW_HOST_STATE_DIR"; echo 2 >"$FLEETS/lk/store/fleet-repo-epoch"; echo owed >"$FLEETS/lk/store/restage-owed/l-1"
echo veto >"$STATE/l-1.rs"; rm -f "$STATE/l-1.state"; : >"$STATE/exec"; : >"$STATE/calls"
OUT="$(flock "$CREW_HOST_STATE_DIR/.host-maintenance.lock" env CF_EXEC_OK=1 bash "$CLI" --fleet lk tick 2>&1)"; RC=$?
t lift-skipped-under-the-host-lock "1 0 owed no 0" "$(grep -c '^tick: SKIPPED — the host maintenance lock is held' <<<"$OUT") $(grep -c registry-sync "$STATE/exec") $(head -1 "$FLEETS/lk/store/restage-owed/l-1") $([ -e "$FLEETS/lk/store/intent/l-1" ] && echo yes || echo no) $(grep -cx 'down l-1' "$STATE/calls")"
# ...and the hold of a refused fleet the same.
printf 'o/l\no/m\n' >"$FLEETS/lk/repos.txt"; sed -i 's/^FLEET_REPO=.*/FLEET_REPO=/' "$FLEETS/lk/fleet.conf"
rm -f "$STATE/l-1.rs"; : >"$STATE/calls"
OUT="$(flock "$CREW_HOST_STATE_DIR/.host-maintenance.lock" env CF_EXEC_OK=1 bash "$CLI" --fleet lk tick 2>&1)"; RC=$?
t hold-skipped-under-the-host-lock "1 no 0" "$(grep -c 'SKIPPED — the host maintenance lock is held' <<<"$OUT") $([ -e "$FLEETS/lk/store/intent/l-1" ] && echo yes || echo no) $(grep -cx 'down l-1' "$STATE/calls")"
echo stopped >"$STATE/l-1.state"
rm -rf "$FLEETS/lk"
# The running wake leaves an owed member to the lift (#1028 r10 F2): no
# strict gate under a run, nor inside its back-off; its board is read again.
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES w-2"
capture init --fleet wk --repo o/a
printf 'w-2 claude triage\n' >>"$FLEETS/wk/fleet.roster"
mkdir -p "$FLEETS/wk/store/restage-owed"; echo 2 >"$FLEETS/wk/store/fleet-repo-epoch"; echo owed >"$FLEETS/wk/store/restage-owed/w-2"
rm -f "$STATE/w-2.state"; : >"$STATE/w-2.busy"; : >"$STATE/exec"
CF_EXEC_OK=1 capture --fleet wk tick
t wake-busy-owed-not-gated "0 owed" "$(grep -c registry-sync "$STATE/exec") $(head -1 "$FLEETS/wk/store/restage-owed/w-2")"
rm -f "$STATE/w-2.busy"; printf 'owed\nthe sync failed\n1\n%s\n' "$(date +%s)" >"$FLEETS/wk/store/restage-owed/w-2"; : >"$STATE/exec"
find "$FLEETS/wk" -path '*digest*' -type f -delete 2>/dev/null || true
CF_EXEC_OK=1 capture --fleet wk tick
t wake-backed-off-owed-not-gated "0 owed" "$(grep -c registry-sync "$STATE/exec") $(head -1 "$FLEETS/wk/store/restage-owed/w-2")"
# A run that takes the duty lock between the probe and the lift's own hold
# (#1028 r10 F3a): nothing staged under it.
rm -f "$FLEETS/wk/store/restage-owed/w-2"; echo owed >"$FLEETS/wk/store/restage-owed/w-2"; : >"$STATE/w-2.nolock"; : >"$STATE/exec"
CF_EXEC_OK=1 capture --fleet wk tick
t lift-needs-the-duty-lock "0 owed 1" "$(grep -c registry-sync "$STATE/exec") $(head -1 "$FLEETS/wk/store/restage-owed/w-2") $(grep -c '^  w-2: owes a re-stage — its duty lock could not be taken' <<<"$OUT")"
rm -f "$STATE/w-2.nolock"; echo stopped >"$STATE/w-2.state"; rm -f "$CREW_HOST_STATE_DIR/restage-epoch/w-2"
rm -rf "$FLEETS/wk"
# Eager marking is for members on duty (#1028 r10 F5): one the operator
# stopped, or unhired, is asked at its own start, which gates.
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES e-1 e-2 e-3"
capture init --fleet em --repo o/e
printf 'e-1 claude builder\ne-2 claude builder\ne-3 claude builder\n' >>"$FLEETS/em/fleet.roster"
mkdir -p "$FLEETS/em/store/intent"; echo 2 >"$FLEETS/em/store/fleet-repo-epoch"
for cf_b in e-1 e-2 e-3; do echo stopped >"$STATE/$cf_b.state"; rm -f "$CREW_HOST_STATE_DIR/restage-epoch/$cf_b"; done
printf 'stopped 2026-12-01T00:00:00Z dan\n' >"$FLEETS/em/store/intent/e-1"; printf 'off-duty 2026-12-01T00:00:00Z dan\n' >"$FLEETS/em/store/intent/e-2"
capture --fleet em tick
t eager-marking-only-on-duty "no no yes" "$([ -e "$FLEETS/em/store/restage-owed/e-1" ] && echo yes || echo no) $([ -e "$FLEETS/em/store/restage-owed/e-2" ] && echo yes || echo no) $([ -e "$FLEETS/em/store/restage-owed/e-3" ] && echo yes || echo no)"
# The operator's start as it is, on a migrated fleet, holds (#1028 r9 M5):
# its record is the fleet's epoch, so the next tick does not owe it again.
echo veto >"$STATE/e-1.rs"
CF_EXEC_OK=1 capture --fleet em start e-1
cf_em_started="$(grep -c '^  e-1: started as it is, by the operator' <<<"$OUT")"
CF_EXEC_OK=1 capture --fleet em tick
t operator-start-as-is-stays-settled "1 em:2 no" "$cf_em_started $(cat "$CREW_HOST_STATE_DIR/restage-epoch/e-1" 2>/dev/null) $([ -e "$FLEETS/em/store/restage-owed/e-1" ] && echo yes || echo no)"
rm -f "$STATE/e-1.rs"
for cf_b in e-1 e-2 e-3; do echo stopped >"$STATE/$cf_b.state"; rm -f "$CREW_HOST_STATE_DIR/restage-epoch/$cf_b"; done
rm -rf "$FLEETS/em"
# An owed member up whose duty lock cannot be read is said once after three
# ticks in a row (#1028 r10 F3b), and crew status says it.
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES u-9"
capture init --fleet ur --repo o/u
printf 'u-9 claude builder\n' >>"$FLEETS/ur/fleet.roster"
printf 'FLEET_FLOOR_ALERT_CHANNEL="%s"\n' "$TMP/alert.sh" >>"$FLEETS/ur/fleet.conf"
mkdir -p "$FLEETS/ur/store/restage-owed"; echo 2 >"$FLEETS/ur/store/fleet-repo-epoch"; echo owed >"$FLEETS/ur/store/restage-owed/u-9"
rm -f "$STATE/u-9.state"; : >"$STATE/u-9.unreadable"
for _ in 1 2 3 4 5 6; do CF_EXEC_OK=1 capture --fleet ur tick; done
t unreadable-lock-alerts-once 1 "$(grep -c 'fleet ur: u-9 owes a re-stage .* duty lock could not be read for [0-9]* ticks' "$TMP/alerts")"
CF_EXEC_OK=1 capture --fleet ur status
t unreadable-lock-in-status 1 "$(grep -c '^  u-9: its duty lock could not be read for 6 ticks — not re-staged while a run may be going$' <<<"$OUT")"
rm -f "$STATE/u-9.unreadable"; echo stopped >"$STATE/u-9.state"
rm -rf "$FLEETS/ur"
# A member the host holds, up, whose duty lock cannot be read is not re-
# staged under it (#1028 r11, p7): said, its crontab commented, and counted.
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES h-7"
capture init --fleet h7 --repo o/h
printf 'h-7 claude builder\n' >>"$FLEETS/h7/fleet.roster"
mkdir -p "$FLEETS/h7/store/restage-owed" "$FLEETS/h7/store/intent"; echo 2 >"$FLEETS/h7/store/fleet-repo-epoch"; echo owed >"$FLEETS/h7/store/restage-owed/h-7"
printf 'stopped 2026-12-01T00:00:00Z host(#1014)\n' >"$FLEETS/h7/store/intent/h-7"
rm -f "$STATE/h-7.state"; : >"$STATE/h-7.unreadable"; : >"$STATE/exec"; : >"$STATE/calls"
CF_EXEC_OK=1 capture --fleet h7 tick
t held-unreadable-not-restaged "0 0 1 1 owed" "$(grep -c registry-sync "$STATE/exec") $(grep -cx 'lock-take h-7' "$STATE/calls") $(grep -c '^  h-7: its duty lock could not be read — its crontab commented; not re-staged under a run that may be going$' <<<"$OUT") $(cat "$FLEETS/h7/store/restage-unreadable/h-7") $(head -1 "$FLEETS/h7/store/restage-owed/h-7")"
rm -f "$STATE/h-7.unreadable"; echo stopped >"$STATE/h-7.state"
rm -rf "$FLEETS/h7"
# crew up whose owed member's guest does not answer takes it down again
# (#1028 r7 F3), its debt kept for its next start.
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES n-1"
capture init --fleet nu --repo o/n
printf 'n-1 claude triage\n' >>"$FLEETS/nu/fleet.roster"
printf 'HOST_TICK_READY_S=1\n' >>"$FLEETS/nu/fleet.conf"
mkdir -p "$FLEETS/nu/store/restage-owed"; echo owed >"$FLEETS/nu/store/restage-owed/n-1"
echo stopped >"$STATE/n-1.state"; : >"$STATE/calls"
CF_DOWN_RECORDS=1 capture --fleet nu up n-1
t up-unanswering-owed-taken-down "1 stopped owed" "$(grep -c '^n-1: its guest did not answer within 1s — taken down again' <<<"$OUT") $(cat "$STATE/n-1.state") $(head -1 "$FLEETS/nu/store/restage-owed/n-1")"
rm -rf "$FLEETS/nu"
# crew hire is the operator's (#1028 r7 F5): an off-duty member owed, whose
# box's veto fails its re-stage, is hired back as it is — installed first,
# then the gate, said — and its debt dropped.
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES k-1"
capture init --fleet kh --repo o/k
printf 'k-1 claude triage\n' >>"$FLEETS/kh/fleet.roster"
mkdir -p "$FLEETS/kh/store/intent" "$FLEETS/kh/store/restage-owed"
printf 'off-duty 2026-12-01T00:00:00Z dan\n' >"$FLEETS/kh/store/intent/k-1"; echo owed >"$FLEETS/kh/store/restage-owed/k-1"
echo stopped >"$STATE/k-1.state"; echo veto >"$STATE/k-1.rs"
CF_EXEC_OK=1 CREW_HOST_CPUS=32 CREW_HOST_MEM_BYTES=$((64*1024*1024*1024)) CREW_HOST_MEM_AVAILABLE_BYTES=$((60*1024*1024*1024)) capture --fleet kh hire k-1
t hire-goes-ahead-as-it-is "no no 1 0" "$([ -e "$FLEETS/kh/store/intent/k-1" ] && echo yes || echo no) $([ -e "$FLEETS/kh/store/restage-owed/k-1" ] && echo yes || echo no) $(grep -c '^  k-1: started as it is, by the operator' <<<"$OUT") $(grep -c 'held' <<<"$OUT")"
echo stopped >"$STATE/k-1.state"
rm -rf "$FLEETS/kh"
# The migration marks every member owed, asleep ones too (#1028 review r5,
# H1): one asleep at the migration is re-staged, strictly, at its next start.
capture init --fleet pa
printf 'p-1 claude triage\n' >>"$FLEETS/pa/fleet.roster"
export CF_EXTRA_BOXES="$CF_EXTRA_BOXES p-1"
printf 'o/a\n' >"$FLEETS/pa/repos.txt"; echo stopped >"$STATE/p-1.state"
CF_EXEC_OK=1 capture --fleet pa fleet migrate-repo
t migrate-marks-an-asleep-member-owed "no owed" "$([ -e "$FLEETS/pa/store/intent/p-1" ] && echo yes || echo no) $(head -1 "$FLEETS/pa/store/restage-owed/p-1")"
echo veto >"$STATE/p-1.rs"; : >"$STATE/exec"
CF_EXEC_OK=1 CREW_HOST_CPUS=32 CREW_HOST_MEM_BYTES=$((64*1024*1024*1024)) CREW_HOST_MEM_AVAILABLE_BYTES=$((60*1024*1024*1024)) capture --fleet pa tick
t migrate-asleep-member-restaged-strictly-at-its-start "stopped host(#1014) failed 1 0" "$(awk '{print $1, $3}' "$FLEETS/pa/store/intent/p-1") $(head -1 "$FLEETS/pa/store/restage-owed/p-1") $(grep -c registry-sync "$STATE/exec") $(grep -c -- '---RESUME_SH---' "$STATE/exec")"
rm -rf "$FLEETS/pa"
for cf_b in alpha beta floor1 $CF_EXTRA_BOXES; do
  if [ -e "$TMP/states-saved/$cf_b.state" ]; then cp -p "$TMP/states-saved/$cf_b.state" "$STATE/"; else rm -f "$STATE/$cf_b.state"; fi
done
# A FLEET_REPO inside crew config's managed block is named, and migrate
# does not take it (#1028 review r3).
capture init --fleet mb
printf '# --- managed by crew config (do not edit below) ---\nFLEET_REPO=o/m\n' >>"$FLEETS/mb/fleet.conf"
capture --fleet mb up
t managed-fleet-repo-refused "1 1" "$RC $(grep -cxF "crew: up refuses: FLEET_REPO in $FLEETS/mb/fleet.conf is inside the managed block — move it above the marker (# --- managed by crew config (do not edit below) ---); one fleet, one repository (#1014)" <<<"$OUT")"
capture --fleet mb fleet migrate-repo
t managed-fleet-repo-migrate-refused "1 1" "$RC $(grep -c 'is inside the managed block — move it above the marker' <<<"$OUT")"
rm -rf "$FLEETS/mb"
# The migration's checks are made again under the lock (#1028 review L-b):
# a repos.txt changed while it waited is what it reads.
capture init --fleet lb
printf 'o/l\n' >"$FLEETS/lb/repos.txt"
exec {cf_lfd}<>"$FLEETS/lb/.config.lock"; flock "$cf_lfd"
CREW_CONFIG_LOCK_WAIT_S=30 bash "$CLI" --fleet lb fleet migrate-repo >"$TMP/lb.out" 2>&1 {cf_lfd}<&- &
cf_lpid=$!
sleep 2
printf 'o/l\no/m\n' >"$FLEETS/lb/repos.txt"
flock -u "$cf_lfd"; exec {cf_lfd}<&-
wait "$cf_lpid"; RC=$?
t migrate-rechecks-under-the-lock "1 1 0" "$RC $(grep -c 'this fleet works 2 repositories in repos.txt' "$TMP/lb.out") $(grep -c '^FLEET_REPO=o/' "$FLEETS/lb/fleet.conf")"
# A symlinked fleet.conf is written where it points, the link kept, with
# its mode (#1028 review L-c).
printf 'o/l\n' >"$FLEETS/lb/repos.txt"
mv "$FLEETS/lb/fleet.conf" "$TMP/lb-real.conf"; chmod 600 "$TMP/lb-real.conf"
ln -s "$TMP/lb-real.conf" "$FLEETS/lb/fleet.conf"
capture --fleet lb fleet migrate-repo
t migrate-follows-a-symlinked-conf "0 link 1 600" "$RC $([ -L "$FLEETS/lb/fleet.conf" ] && echo link || echo file) $(grep -c '^FLEET_REPO=o/l$' "$TMP/lb-real.conf") $(stat -c %a "$TMP/lb-real.conf")"
capture fleet rm lb --yes
rm -f "$FLEETS/lb/fleet.conf" "$TMP/lb-real.conf"
# A FLEET_REPO that is not one owner/name is refused and never read; the
# shell's `export` form is read, and so are its writes.
sed -i 's|^FLEET_REPO=o/m$|FLEET_REPO="o/m o/n"|' "$FLEETS/ml/fleet.conf"
capture --fleet ml up
t invalid-fleet-repo-refused "1 1" "$RC $(grep -cxF "crew: up refuses: FLEET_REPO=o/m o/n in $FLEETS/ml/fleet.conf is not one owner/name repository — one fleet, one repository (#1014)" <<<"$OUT")"
sed -i 's|^FLEET_REPO=.*$|FLEET_REPO=o/..|' "$FLEETS/ml/fleet.conf"
capture --fleet ml up
t only-dots-fleet-repo-refused "1 1" "$RC $(grep -c 'FLEET_REPO=o/.. in .* is not one owner/name repository' <<<"$OUT")"
sed -i 's|^FLEET_REPO=.*$|export FLEET_REPO=o/m|' "$FLEETS/ml/fleet.conf"
capture --fleet ml up --dry-run
t export-fleet-repo-is-read "0 0" "$RC $(grep -c 'FLEET_REPO\|repos.txt' <<<"$OUT")"
cf_wfns="CREW_ROOT='$ROOT'; source '$ROOT/shared/lib/host/fleetconf.sh'
$(for cf_f in fleet_repo_valid fleet_repo_locked fleet_repo_unheld fleet_repo_write fleet_repo_write_locked; do sed -n "/^$cf_f() {/,/^}/p" "${CREW_CLI_SOURCES[@]}"; done)"
bash -c "die() { echo \"\$*\" >&2; exit 1; }; $cf_re; $cf_wfns"'; fleet_repo_write "$1" o/w' _ "$FLEETS/ml"
t write-replaces-an-export-line "FLEET_REPO=o/w|0" "$(grep -E '^(export )?FLEET_REPO=' "$FLEETS/ml/fleet.conf" | paste -sd'|' -)|$(grep -c '^export FLEET_REPO' "$FLEETS/ml/fleet.conf")"
# crew config's managed block (#1015/#1022) ends fleet.conf: a FLEET_REPO is
# written above its mark, never below; one inside it is crew config's.
cf_mark='# --- managed by crew config (do not edit below) ---'
printf '# mine\nFLEET_BENCH=x\n%s\nFLEET_HUMAN=m\n' "$cf_mark" >"$FLEETS/ml/fleet.conf"
bash -c "die() { echo \"\$*\" >&2; exit 1; }; $cf_re; $cf_wfns"'; fleet_repo_write "$1" o/w' _ "$FLEETS/ml"
t write-goes-above-the-managed-mark "# mine|FLEET_BENCH=x|FLEET_REPO=o/w|$cf_mark|FLEET_HUMAN=m" "$(paste -sd'|' "$FLEETS/ml/fleet.conf")"
bash -c "die() { echo \"\$*\" >&2; exit 1; }; $cf_re; $cf_wfns"'; fleet_repo_write "$1" o/v' _ "$FLEETS/ml"
t write-replaces-above-the-managed-mark "# mine|FLEET_BENCH=x|FLEET_REPO=o/v|$cf_mark|FLEET_HUMAN=m" "$(paste -sd'|' "$FLEETS/ml/fleet.conf")"
printf '# mine\n%s\nFLEET_REPO=o/managed\n' "$cf_mark" >"$FLEETS/ml/fleet.conf"
OUT="$(bash -c "die() { echo \"\$*\" >&2; exit 1; }; $cf_re; $cf_wfns"'; fleet_repo_write "$1" o/w' _ "$FLEETS/ml" 2>&1)"; RC=$?
t write-refuses-a-managed-fleet-repo "1 1 # mine|$cf_mark|FLEET_REPO=o/managed" "$RC $(grep -c "inside the managed block, which crew config keeps and does not set it in — edit fleet.conf by hand and move it above the marker; nothing written" <<<"$OUT") $(paste -sd'|' "$FLEETS/ml/fleet.conf")"
# ...in the floor's words too, word for word (#1028 review r4).
t write-managed-refusal-is-the-floors "$(sed -n 's/^crew: //p' <<<"$OUT" | head -1)" \
  "$(PYTHONPATH="$ROOT/fleet-floor/server" python3 -c '
import sys
from floor import fleetrepo as F
try:
    F.write_locked(sys.argv[1], "o/w")
except F.Managed as e:
    print(e)' "$FLEETS/ml")"
# THE LOCK IS NOT INHERITED (#1028 review L3): a child the locked command
# starts holds no descriptor of it.
t lock-is-not-inherited-by-children 0 \
  "$(bash -c "$cf_wfns"'; fleet_repo_locked "$1" sh -c "ls -l /proc/\$\$/fd | grep -c config.lock"' _ "$FLEETS/ml")"
rm -rf "$FLEETS/one" "$FLEETS/mr" "$FLEETS/ml" "$FLEETS/dg" "$FLEETS/ag" "$FLEETS/lb"
unset CF_EXTRA_BOXES

suite_finish
