#!/usr/bin/env bash
# shellcheck disable=SC2016  # the single-quoted stubs expand in the shells that run them
# shared/test/service.sh — crew as a system service (#822), offline.
#
# `crew service setup | check | teardown` and the re-run of every other verb as
# the service account, against a fixture host: every privileged command
# (groupadd, useradd, systemctl, visudo, box, runuser, sudo, …) is a stub on
# PATH that logs its argv and keeps one marker file per fact, and every path is
# a fixture dir (CREW_ETC_DIR, CREW_DATA_DIR, CREW_SYSTEMD_DIR, CREW_SUDOERS_DIR).
# CREW_SERVICE_ASSUME_ROOT=1 stands in for root.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=shared/test/lib.sh
source "$HERE/lib.sh"
unset CREW_CONFIG_DIR CREW_EXPECT_OPERATOR_CONFIG
unset CREW_FLEET CREW_FLEETS_DIR CREW_HOST_STATE_DIR CREW_BOX_ENTRY_MODE
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
export XDG_CONFIG_HOME="$TMP/xdg-empty"
mkdir -p "$XDG_CONFIG_HOME" "$TMP/bin" "$TMP/marks"
export CREW_ETC_DIR="$TMP/etc" CREW_DATA_DIR="$TMP/data" CREW_SYSTEMD_DIR="$TMP/systemd" CREW_SUDOERS_DIR="$TMP/sudoers.d"
SV_REALID="$(command -v id)"; SV_REALINSTALL="$(command -v install)"
export SV_LOG="$TMP/calls" SV_MARK="$TMP/marks" SV_REALID SV_REALINSTALL
: >"$SV_LOG"
CLI="$ROOT/cli/crew"
stub() { printf '#!/usr/bin/env bash\n%s\n' "$2" >"$TMP/bin/$1"; chmod +x "$TMP/bin/$1"; }
log='printf "%s %s\n" "$(basename "$0")" "$*" >>"$SV_LOG"'
stub box "$log"'
case "$1" in
  --version) echo "box ${SV_BOX:-0.11.0} (x)" ;;
  list) echo "[]" ;;
  grant) [ -z "${SV_GRANT_FAIL:-}" ] || exit 1 ;;
  revoke) echo "box BOX_YES=${BOX_YES:-}" >>"$SV_LOG"; [ -z "${SV_REVOKE_FAIL:-}" ] || { echo "box revoke: refusing" >&2; exit 1; } ;;
esac'
stub groupadd "$log"'; : >"$SV_MARK/group-${!#}"'
stub groupdel "$log"'; rm -f "$SV_MARK/group-$1"'
stub useradd "$log"'; : >"$SV_MARK/user-${!#}"'
stub userdel "$log"'; rm -f "$SV_MARK/user-$1"'
stub getent "$log"'; [ "$1" = group ] && [ -e "$SV_MARK/group-$2" ]'
stub id '
case "$*" in
  -un) echo "${SV_ME:-operator}" ;;
  -u) if [ -n "${SV_ROOT:-}" ]; then echo 0; else echo 1000; fi ;;
  -nG) echo "${SV_GROUPS:-operator}" ;;
  "-u "*) [ -e "$SV_MARK/user-$2" ] && echo 999 || exit 1 ;;
  *) exec "$SV_REALID" "$@" ;;
esac'
stub systemctl "$log"'
case "$1" in
  enable) shift; [ "$1" = --now ] && shift; for u in "$@"; do : >"$SV_MARK/active-$u"; done ;;
  disable) shift; [ "$1" = --now ] && shift; for u in "$@"; do rm -f "$SV_MARK/active-$u"; done ;;
  is-active) [ -e "$SV_MARK/active-${!#}" ] ;;
  show) [ -n "${SV_FLOOR_PID:-}" ] && echo "$SV_FLOOR_PID" || echo 0 ;;
esac'
stub visudo "$log"'; [ -z "${SV_VISUDO_FAIL:-}" ]'
stub install '
args=(); skip=0
for a in "$@"; do
  if [ "$skip" = 1 ]; then skip=0; continue; fi
  case "$a" in -o|-g) skip=1 ;; *) args+=("$a") ;; esac
done
exec "$SV_REALINSTALL" "${args[@]}"'
stub chgrp ':'
stub stat 'case "$*" in "-c %U:%G "*) echo "${SV_OWNER:-crew:crew}" ;; *) exec /usr/bin/stat "$@" ;; esac'
stub runuser "$log"'
[ "$1" = -u ] && u="$2" && shift 3
export SV_ME="$u"
exec "$@"'
stub sudo "$log"
export PATH="$TMP/bin:$PATH"
export CREW_SERVICE_UNIT_PATH="$TMP/bin:/usr/bin:/bin"
calls() { grep -c -- "$1" "$SV_LOG" || true; }
crew() { bash "$CLI" "$@"; }
capture() { OUT="$(crew "$@" 2>&1)"; RC=$?; }

# --- setup: the refusals -------------------------------------------------------------
capture service setup
t setup-refuses-a-non-root-caller 1 "$RC"
t setup-says-as-root 1 "$(grep -c 'crew service setup runs as root' <<<"$OUT")"
# #837: a box the units cannot find (a per-user install) is named, not met later.
OUT="$(CREW_SERVICE_ASSUME_ROOT=1 CREW_SERVICE_UNIT_PATH=/nonexistent bash "$CLI" service setup 2>&1)"; RC=$?
t setup-refuses-a-box-off-the-units-path 1 "$RC"
t setup-...naming-a-system-wide-install 1 "$(grep -c 'needs box installed system-wide, on the PATH its units run with (/nonexistent)' <<<"$OUT")"
t setup-...before-any-account 0 "$(calls '^useradd\|^groupadd')"
# The engine's tools on the units' PATH (#864): $TMP/bin holds box and no gh.
OUT="$(CREW_SERVICE_ASSUME_ROOT=1 CREW_SERVICE_UNIT_PATH="$TMP/bin" bash "$CLI" service setup 2>&1)"; RC=$?
t setup-refuses-a-host-without-gh 1 "$RC"
t setup-names-gh-and-why 1 "$(grep -c "needs 'gh' installed system-wide, on the PATH its units run with ($TMP/bin): the engine reads GitHub with gh" <<<"$OUT")"
t setup-without-gh-makes-nothing 0 "$(calls '^useradd\|^groupadd')"
OUT="$(CREW_SERVICE_ASSUME_ROOT=1 SV_BOX=0.10.0 bash "$CLI" service setup 2>&1)"; RC=$?
t setup-refuses-box-below-0.11 1 "$RC"
t setup-names-the-grant-it-needs 1 "$(grep -c 'needs box 0.11.0 or later (its service grants' <<<"$OUT")"
OUT="$(CREW_SERVICE_ASSUME_ROOT=1 SV_VISUDO_FAIL=1 bash "$CLI" service setup --no-start --cli /usr/local/bin/crew 2>&1)"; RC=$?
t setup-refuses-a-rule-visudo-rejects 1 "$RC"
t setup-writes-no-unvalidated-rule 0 "$(find "$CREW_SUDOERS_DIR" -type f 2>/dev/null | grep -c . || true)"
rm -rf "$CREW_ETC_DIR" "$CREW_DATA_DIR" "$TMP/marks"/*; : >"$SV_LOG"

# --- setup: everything, in order ------------------------------------------------------
OUT="$(CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service setup --cli "$CLI" 2>&1)"; RC=$?
t setup-exits-0 0 "$RC"
t setup-creates-the-group "groupadd --system crew" "$(grep '^groupadd ' "$SV_LOG")"
t setup-creates-the-account "useradd --system --gid crew --home-dir $CREW_DATA_DIR --no-create-home --shell /usr/sbin/nologin crew" "$(grep '^useradd ' "$SV_LOG")"
t setup-makes-the-data-dirs 3 "$(for d in "$CREW_DATA_DIR" "$CREW_DATA_DIR/fleets" "$CREW_DATA_DIR/state"; do [ -d "$d" ] && echo y; done | grep -c y)"
t setup-grants-with-default-caps 1 "$(grep -cE '^box grant --service crew --share crew --instances 6 --memory [0-9]+MiB --cpu [0-9]+$' "$SV_LOG")"
t setup-grants-before-starting 1 "$(awk '/^box grant/{g=NR} /^systemctl enable/{e=NR} END{print (g && e && g < e) ? 1 : 0}' "$SV_LOG")"
t setup-validates-the-rule 1 "$(grep -c '^visudo -cf ' "$SV_LOG")"
t setup-rule-is-the-cli-and-nothing-else "%crew ALL=(crew) NOPASSWD: $CLI" "$(grep -v '^#' "$CREW_SUDOERS_DIR/crew")"
t setup-writes-service-conf "CREW_SERVICE_USER=crew|CREW_SERVICE_GROUP=crew|CREW_SERVICE_CLI=$CLI|CREW_DATA_DIR=$CREW_DATA_DIR|CREW_UNIT_PREFIX=crew" "$(paste -sd'|' "$CREW_ETC_DIR/service.conf")"
t setup-writes-floor-env-with-a-password 1 "$(grep -cE '^CREW_FLOOR_PASS=[A-Za-z0-9]{12,}$' "$CREW_ETC_DIR/floor.env")"
t setup-floor-env-is-not-world-readable 640 "$(/usr/bin/stat -c %a "$CREW_ETC_DIR/floor.env")"
t setup-writes-thirteen-units 13 "$(find "$CREW_SYSTEMD_DIR" -name 'crew-*' -type f | grep -c .)"
t unit-tick-every-five-minutes 1 "$(grep -cx 'OnCalendar=\*:0/5' "$CREW_SYSTEMD_DIR/crew-tick.timer")"
t unit-timers-catch-up-missed-runs 6 "$(cat "$CREW_SYSTEMD_DIR"/crew-*.timer | grep -cx 'Persistent=true')"
t unit-restart-daily-04-10 1 "$(grep -cx 'OnCalendar=\*-\*-\* 04:10:00' "$CREW_SYSTEMD_DIR/crew-restart.timer")"
t unit-reset-sunday-05-10 1 "$(grep -cx 'OnCalendar=Sun \*-\*-\* 05:10:00' "$CREW_SYSTEMD_DIR/crew-reset.timer")"
t unit-jobs-run-as-the-account 3 "$(cat "$CREW_SYSTEMD_DIR"/crew-{tick,restart,reset}.service | grep -cx 'User=crew')"
t unit-tick-runs-the-cli "ExecStart=$CLI tick" "$(grep '^ExecStart=' "$CREW_SYSTEMD_DIR/crew-tick.service")"
# #993: the disk guard counts a blind pass only from this timer's own runs.
t unit-tick-marks-the-timer-source 1 "$(grep -cx 'Environment=CREW_TICK_SOURCE=timer' "$CREW_SYSTEMD_DIR/crew-tick.service")"
t unit-only-the-tick-marks-the-timer-source 0 "$(cat "$CREW_SYSTEMD_DIR"/crew-{restart,reset}.service | grep -c 'CREW_TICK_SOURCE' || true)"
# #1040: a role service's wake is a unit in its box, never the tick's child —
# the tick's unit kills all it leaves (systemd's default), as before #994.
t unit-no-job-sets-a-killmode 0 "$(cat "$CREW_SYSTEMD_DIR"/crew-{tick,restart,reset}.service | grep -c 'KillMode' || true)"
t unit-restart-is-all "ExecStart=$CLI restart --all" "$(grep '^ExecStart=' "$CREW_SYSTEMD_DIR/crew-restart.service")"
t unit-skips-and-nothing-are-not-failures 3 "$(cat "$CREW_SYSTEMD_DIR"/crew-{tick,restart,reset}.service | grep -cx 'SuccessExitStatus=3 4')"
# #985: the boards the engine keeps, on their own unit, off the tick's grid.
t unit-maintain-every-five-minutes-off-the-tick 1 "$(grep -cx 'OnCalendar=\*:2/5' "$CREW_SYSTEMD_DIR/crew-maintain.timer")"
t unit-maintain-runs-the-cli "ExecStart=$CLI maintain" "$(grep '^ExecStart=' "$CREW_SYSTEMD_DIR/crew-maintain.service")"
t unit-maintain-runs-as-the-account 1 "$(grep -cx 'User=crew' "$CREW_SYSTEMD_DIR/crew-maintain.service")"
t unit-maintain-is-a-oneshot-with-a-backstop "Type=oneshot|TimeoutStartSec=290" "$(grep -E '^(Type|TimeoutStartSec)=' "$CREW_SYSTEMD_DIR/crew-maintain.service" | paste -sd'|' -)"
t unit-tick-runs-no-maintain 0 "$(grep -c maintain "$CREW_SYSTEMD_DIR/crew-tick.service" || true)"
# #984: the backup units run as root — backup.env is root's — daily and weekly.
t unit-backup-daily-03-32 1 "$(grep -cx 'OnCalendar=\*-\*-\* 03:32:00' "$CREW_SYSTEMD_DIR/crew-backup.timer")"
t unit-backup-check-sunday-03-50 1 "$(grep -cx 'OnCalendar=Sun \*-\*-\* 03:50:00' "$CREW_SYSTEMD_DIR/crew-backup-check.timer")"
t unit-backup-runs-as-root 0 "$(cat "$CREW_SYSTEMD_DIR"/crew-backup{,-check}.service | grep -c '^User=' || true)"
t unit-backup-runs-the-cli "ExecStart=$CLI backup run" "$(grep '^ExecStart=' "$CREW_SYSTEMD_DIR/crew-backup.service")"
t unit-backup-check-prunes-then-checks "ExecStart=$CLI backup prune|ExecStart=$CLI backup check" "$(grep '^ExecStart=' "$CREW_SYSTEMD_DIR/crew-backup-check.service" | paste -sd'|' -)"
t unit-backup-busy-is-not-a-failure 2 "$(cat "$CREW_SYSTEMD_DIR"/crew-backup{,-check}.service | grep -cx 'SuccessExitStatus=4')"
t setup-says-backups-are-not-set-up 1 "$(grep -c "^  backups: not set up — write $CREW_ETC_DIR/backup.env" <<<"$OUT")"
t unit-floor-reads-floor-env 1 "$(grep -cx "EnvironmentFile=$CREW_ETC_DIR/floor.env" "$CREW_SYSTEMD_DIR/crew-floor.service")"
t unit-floor-runs-as-the-account 1 "$(grep -cx 'User=crew' "$CREW_SYSTEMD_DIR/crew-floor.service")"
t setup-reloads-and-starts "systemctl daemon-reload|systemctl enable --now crew-floor.service crew-tick.timer crew-maintain.timer crew-restart.timer crew-reset.timer|systemctl show -p MainPID --value crew-floor.service" "$(grep '^systemctl' "$SV_LOG" | paste -sd'|' -)"
# #831: a crew server starts with no fleets — the floor's New fleet makes the first.
t setup-makes-no-fleet 0 "$(calls 'init --fleet')"
t setup-leaves-the-index-empty 0 "$(find "$CREW_DATA_DIR/fleets" -mindepth 1 | grep -c . || true)"
t setup-says-there-is-no-fleet-yet 1 "$(grep -c "^  fleets: none yet — the floor's New fleet makes the first$" <<<"$OUT")"
t setup-points-at-new-fleet 1 "$(grep -c 'then, in the floor: New fleet, add its members on Members, and Create each one' <<<"$OUT")"
t setup-tells-the-next-steps 1 "$(grep -c "the engine's GitHub App: the floor's Credentials → Engine" <<<"$OUT")"
t setup-no-longer-asks-for-a-gh-login 0 "$(grep -c 'gh auth login' <<<"$OUT" || true)"
PASS1="$(grep '^CREW_FLOOR_PASS=' "$CREW_ETC_DIR/floor.env")"

# --- setup again converges and changes nothing -----------------------------------------
: >"$SV_LOG"
OUT="$(CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service setup --cli "$CLI" 2>&1)"; RC=$?
t setup-again-exits-0 0 "$RC"
t setup-again-creates-no-account 0 "$(calls '^useradd\|^groupadd')"
t setup-again-keeps-the-password "$PASS1" "$(grep '^CREW_FLOOR_PASS=' "$CREW_ETC_DIR/floor.env")"
t setup-again-changes-no-unit 13 "$(grep -c '  unit crew-.*: same$' <<<"$OUT")"
t setup-again-makes-no-fleet 0 "$(calls 'init --fleet')"
OUT="$(CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service setup --cli "$CLI" --fleet main 2>&1)"; RC=$?
t setup-with-a-fleet-is-refused 1 "$RC"
t setup-with-a-fleet-makes-none 0 "$(find "$CREW_DATA_DIR/fleets" -mindepth 1 | grep -c . || true)"
: >"$SV_LOG"
CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service setup --cli "$CLI" --instances 3 --memory 4GiB >/dev/null 2>&1
t setup-caps-are-flags "box grant --service crew --share crew --instances 3 --memory 4GiB" "$(grep '^box grant' "$SV_LOG")"
: >"$SV_LOG"
CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service setup --cli "$CLI" --no-caps >/dev/null 2>&1
t setup-no-caps-grants-bare "box grant --service crew --share crew" "$(grep '^box grant' "$SV_LOG")"

# --- a running floor from another tree is restarted (the upgrade path) -------------------
PROC="$TMP/proc"; mkdir -p "$PROC/4242"
printf 'python3\0/opt/crew/versions/0.1.4-old/fleet-floor/server/floor.py\0' >"$PROC/4242/cmdline"
: >"$SV_LOG"
OUT="$(CREW_SERVICE_PROC_DIR="$PROC" SV_FLOOR_PID=4242 CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service setup --cli "$CLI" 2>&1)"
t upgrade-restarts-a-floor-on-another-tree 1 "$(grep -c '^systemctl restart crew-floor.service$' "$SV_LOG")"
t upgrade-says-which-tree-it-ran 1 "$(grep -c '  restarted: crew-floor.service — it was running /opt/crew/versions/0.1.4-old, now ' <<<"$OUT")"
printf 'python3\0%s/fleet-floor/server/floor.py\0' "$ROOT" >"$PROC/4242/cmdline"
: >"$SV_LOG"
OUT="$(CREW_SERVICE_PROC_DIR="$PROC" SV_FLOOR_PID=4242 CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service setup --cli "$CLI" 2>&1)"
t a-floor-on-this-tree-is-left-alone 0 "$(grep -c '^systemctl restart' "$SV_LOG")"
printf 'bash\0/usr/local/bin/crew\0floor\0' >"$PROC/4242/cmdline"
: >"$SV_LOG"
CREW_SERVICE_PROC_DIR="$PROC" SV_FLOOR_PID=4242 CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service setup --cli "$CLI" >/dev/null 2>&1
t a-floor-still-starting-is-left-alone 0 "$(grep -c '^systemctl restart' "$SV_LOG")"
: >"$SV_LOG"
OUT="$(CREW_SERVICE_PROC_DIR="$PROC" SV_FLOOR_PID=4242 CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service setup --cli "$CLI" --no-start 2>&1)"
t no-start-restarts-nothing 0 "$(grep -c '^systemctl restart' "$SV_LOG")"

# --- check -------------------------------------------------------------------------------
OUT="$(CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service check 2>&1)"; RC=$?
t check-a-clean-service-is-0 0 "$RC"
t check-says-clean 1 "$(grep -cx 'service: clean' <<<"$OUT")"
t check-notes-backups-not-set-up 1 "$(grep -c "^  note   backups: not set up ($CREW_ETC_DIR/backup.env is missing)" <<<"$OUT")"
t check-says-the-engine-never-as-drift 1 "$(grep -c '^  note   engine: ' <<<"$OUT")"
# #885: a failing `crew engine` is said with its own words, and run from /.
t check-the-engine-note-names-a-failure 1 "$(grep -cE '^  note   engine: (crew engine did not answer \(.+\)|.+)$' <<<"$OUT")"
# Once backup.env exists, setup enables the backup timers and check owes them.
printf 'RESTIC_REPOSITORY=/nowhere\n' >"$CREW_ETC_DIR/backup.env"
: >"$SV_LOG"
OUT="$(CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service setup --cli "$CLI" 2>&1)"
t setup-enables-the-backup-timers-once-configured 1 "$(grep -cx 'systemctl enable --now crew-backup.timer crew-backup-check.timer' "$SV_LOG")"
rm -f "$TMP/marks/active-crew-backup-check.timer"
OUT="$(CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service check 2>&1)"; RC=$?
t check-owes-the-backup-timers-once-configured 1 "$RC"
t check-names-the-backup-timer 1 "$(grep -c 'DRIFT  crew-backup-check.timer is not active' <<<"$OUT")"
rm -f "$CREW_ETC_DIR/backup.env"
printf '# hand edit\n' >>"$CREW_SYSTEMD_DIR/crew-tick.timer"
OUT="$(CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service check 2>&1)"; RC=$?
t check-a-changed-unit-is-1 1 "$RC"
t check-names-the-unit 1 "$(grep -c 'DRIFT  unit crew-tick.timer is missing or changed' <<<"$OUT")"
# A host set up before #985 has no maintain unit: check says so.
CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service setup --cli "$CLI" >/dev/null 2>&1
rm -f "$CREW_SYSTEMD_DIR/crew-maintain.service" "$CREW_SYSTEMD_DIR/crew-maintain.timer" "$TMP/marks/active-crew-maintain.timer"
OUT="$(CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service check 2>&1)"; RC=$?
t check-flags-a-missing-maintain-unit 1 "$RC"
t check-names-the-maintain-units 3 "$(grep -cE 'DRIFT  (unit crew-maintain\.(service|timer) is missing or changed|crew-maintain\.timer is not active)' <<<"$OUT")"
CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service setup --cli "$CLI" --no-caps >/dev/null 2>&1
OUT="$(SV_OWNER=root:root CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service check 2>&1)"; RC=$?
t check-names-wrong-ownership 1 "$(grep -c "DRIFT  $CREW_DATA_DIR is not owned by crew:crew (root:root)" <<<"$OUT")"

# --- every other verb runs as the account ---------------------------------------------------
: >"$SV_LOG"
OUT="$(SV_GROUPS='operator crew' bash "$CLI" --fleet main up --dry-run 2>&1)"; RC=$?
t a-member-reruns-through-sudo "sudo -n -H -u crew -- $CLI --fleet main up --dry-run" "$(grep '^sudo ' "$SV_LOG")"
: >"$SV_LOG"
OUT="$(SV_GROUPS='operator crew' CREW_FLEET=main bash "$CLI" status 2>&1)"
t the-fleet-env-travels-as-a-flag "sudo -n -H -u crew -- $CLI --fleet main status" "$(grep '^sudo ' "$SV_LOG")"
: >"$SV_LOG"
OUT="$(bash "$CLI" status 2>&1)"; RC=$?
t a-non-member-is-refused 1 "$RC"
t a-non-member-is-told-the-group 1 "$(grep -c "operator is not in its group 'crew'" <<<"$OUT")"
t a-non-member-runs-nothing 0 "$(calls '^sudo\|^runuser')"
: >"$SV_LOG"
OUT="$(SV_ROOT=1 bash "$CLI" status 2>&1)"
t root-reruns-through-runuser "runuser -u crew -- env HOME=$CREW_DATA_DIR $CLI status" "$(grep '^runuser ' "$SV_LOG" | head -1)"
: >"$SV_LOG"
OUT="$(bash "$CLI" help 2>&1)"
t help-is-not-rerun 0 "$(calls '^sudo')"
t help-teaches-the-service 1 "$(grep -c 'sudo crew service setup' <<<"$OUT")"
: >"$SV_LOG"
OUT="$(SV_ME=crew bash "$CLI" up --dry-run 2>&1)"; RC=$?
t as-the-account-it-runs-here 0 "$(calls '^sudo\|^runuser')"
# #831: no fleet yet — nothing to plan, never the examples' members.
t no-fleet-up-dry-run-is-0 0 "$RC"
t no-fleet-up-dry-run-says-so 1 "$(grep -c "no fleet on this host yet — create one: the floor's New fleet, or crew init --fleet <id>" <<<"$OUT")"
t no-fleet-up-dry-run-plans-nothing 0 "$(grep -c 'would be created' <<<"$OUT" || true)"
OUT="$(SV_ME=crew bash "$CLI" tick 2>&1)"; RC=$?
t no-fleet-the-tick-has-nothing-to-do 4 "$RC"
t no-fleet-the-tick-says-so 1 "$(grep -c '^tick: no fleet on this host yet — nothing to walk' <<<"$OUT")"
OUT="$(SV_ME=crew bash "$CLI" hire x 2>&1)"; RC=$?
t no-fleet-an-acting-verb-refuses 1 "$RC"
t no-fleet-an-acting-verb-names-new-fleet 1 "$(grep -c "no fleet on this host yet — create one" <<<"$OUT")"
t no-fleet-never-the-examples-refusal 0 "$(grep -c 'shipped example' <<<"$OUT" || true)"
OUT="$(SV_ME=crew bash "$CLI" status 2>&1)"; RC=$?
t no-fleet-status-is-0 0 "$RC"
t no-fleet-status-reads-no-examples 0 "$(grep -c 'examples' <<<"$OUT" || true)"
SV_ME=crew bash "$CLI" init --fleet main >/dev/null 2>&1
t the-account-makes-the-first-fleet 1 "$([ -f "$CREW_DATA_DIR/fleets/main/fleet.roster" ] && echo 1 || echo 0)"
OUT="$(SV_ME=crew bash "$CLI" up --dry-run 2>&1)"; RC=$?
t as-the-account-it-reads-the-service-index 1 "$(grep -c '^up --dry-run: 0 would be created' <<<"$OUT")"

# --- teardown -------------------------------------------------------------------------------
: >"$SV_LOG"
OUT="$(CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service teardown 2>&1)"; RC=$?
t teardown-exits-0 0 "$RC"
t teardown-stops-every-unit 13 "$(calls '^systemctl disable --now crew-')"
t teardown-removes-the-units 0 "$(find "$CREW_SYSTEMD_DIR" -name 'crew-*' -type f | grep -c . || true)"
t teardown-stops-before-revoking 1 "$(awk '/^systemctl disable/{d=NR} /^box revoke/{r=NR} END{print (d && r && d < r) ? 1 : 0}' "$SV_LOG")"
t teardown-revokes-the-grant "box revoke crew" "$(grep '^box revoke' "$SV_LOG")"
t teardown-removes-the-rule 0 "$([ -e "$CREW_SUDOERS_DIR/crew" ] && echo 1 || echo 0)"
t teardown-removes-service-conf 0 "$([ -e "$CREW_ETC_DIR/service.conf" ] && echo 1 || echo 0)"
t teardown-keeps-the-data 1 "$([ -f "$CREW_DATA_DIR/fleets/main/fleet.roster" ] && echo 1 || echo 0)"
t teardown-keeps-the-account 0 "$(calls '^userdel')"
t teardown-plain-header-says-no-purge 0 "$(grep -c ', purge' <<<"$OUT")"
t teardown-plain-gives-box-no-consent "box BOX_YES=" "$(grep '^box BOX_YES' "$SV_LOG")"
OUT="$(bash "$CLI" --fleet main hire x 2>&1)"; RC=$?
t no-service-an-index-fixture-still-reads 0 "$(grep -c 'not in its group' <<<"$OUT")"
CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service setup --cli "$CLI" --no-caps >/dev/null 2>&1
: >"$SV_LOG"
OUT="$(CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service teardown --purge 2>&1)"; RC=$?
t teardown-purge-revokes-with-purge "box revoke crew --purge" "$(grep '^box revoke' "$SV_LOG")"
t teardown-purge-removes-account-and-group "userdel crew|groupdel crew" "$(grep -E '^(userdel|groupdel) ' "$SV_LOG" | paste -sd'|' -)"
t teardown-purge-removes-the-data 0 "$([ -e "$CREW_DATA_DIR" ] && echo 1 || echo 0)"
t teardown-purge-gives-box-its-consent "box BOX_YES=1" "$(grep '^box BOX_YES' "$SV_LOG")"
t teardown-purge-says-revoked-purged 1 "$(grep -c 'box grant: revoked (purged)' <<<"$OUT")"

# #858: a revoke box refuses stops teardown before the account goes, says so,
# and a re-run (box's revoke succeeds once nothing is in its way) finishes.
CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service setup --cli "$CLI" --no-caps >/dev/null 2>&1
: >"$SV_LOG"
OUT="$(SV_REVOKE_FAIL=1 CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service teardown --purge 2>&1)"; RC=$?
t w858-failed-revoke-exits-nonzero 1 "$([ "$RC" -ne 0 ] && echo 1 || echo 0)"
t w858-failed-revoke-says-not-revoked 1 "$(grep -c 'box grant: NOT revoked — box revoke crew --purge exited 1' <<<"$OUT")"
t w858-failed-revoke-never-says-revoked 0 "$(grep -c 'box grant: revoked' <<<"$OUT")"
t w858-failed-revoke-names-the-re-run 1 "$(grep -c 'then re-run: sudo crew service teardown --purge' <<<"$OUT")"
t w858-failed-revoke-keeps-service-conf 1 "$([ -e "$CREW_ETC_DIR/service.conf" ] && echo 1 || echo 0)"
t w858-failed-revoke-keeps-the-account 0 "$(calls '^userdel')"
t w858-failed-revoke-keeps-the-data 1 "$([ -e "$CREW_DATA_DIR" ] && echo 1 || echo 0)"
: >"$SV_LOG"
OUT="$(CREW_SERVICE_ASSUME_ROOT=1 bash "$CLI" service teardown --purge 2>&1)"; RC=$?
t w858-re-run-finishes 0 "$RC"
t w858-re-run-removes-account-and-group "userdel crew|groupdel crew" "$(grep -E '^(userdel|groupdel) ' "$SV_LOG" | paste -sd'|' -)"

# --- a host with no service acts on nothing --------------------------------------------------
OUT="$(unset CREW_DATA_DIR; CREW_DATA_DIR="$TMP/nowhere" bash "$CLI" hire x 2>&1)"; RC=$?
t no-service-acting-verb-refuses 1 "$RC"
t no-service-names-service-setup 1 "$(grep -c 'sudo crew service setup' <<<"$OUT")"

suite_finish
