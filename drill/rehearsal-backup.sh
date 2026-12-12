#!/usr/bin/env bash
# drill/rehearsal-backup.sh — the `backup` leg (#991), on a real drill host,
# against a real bucket.
#
# shared/test/cli-backup.sh drills backup and restore against a local restic
# repository. This leg drills the same verbs against the DRILL BUCKET the
# operator configured in /etc/crew/backup.env on the drill host, as root, in
# the order an operator runs them:
#
#   sudo crew backup run        a snapshot of a scratch host to the bucket;
#   sudo crew backup restore --to "$(sudo mktemp -d /var/tmp/crew-restore.XXXXXX)"
#                               restored and verified: every database `ok`,
#                               integrity ok, and the row counts it was backed
#                               up with (the counts this leg seeded);
#   sudo crew backup prune      the retention policy, on the bucket;
#   sudo crew backup check      restic check of the bucket;
#
# then reads the host's own record of the four (`crew backup status --json`).
# The host it backs up is SCRATCH — a fleet store and a scheduler history the
# leg seeds with known rows under a root-owned mktemp dir, with an empty etc
# dir, so no real crew service on the host is read or written. Only the
# credentials are the host's: CREW_BACKUP_ENV points crew at backup.env.
#
# Needs: passwordless sudo (`sudo -n`), restic on root's PATH, and
# /etc/crew/backup.env whose RESTIC_REPOSITORY names a drill bucket (its URL
# contains `drill`): prune forgets by this host's name, so the leg refuses to
# run against a repository that may hold the host's real backups. Without one
# of them the leg's reading is a `skip` naming it, and the round reads
# INCOMPLETE. Verdicts go to REHEARSAL_BACKUP_STATUS.
#
# REHEARSAL_BACKUP_ENV and REHEARSAL_BACKUP_TMPDIR (default /etc/crew/backup.env
# and /var/tmp) are the offline suite's knobs (shared/test/drill-backup.sh).
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CLI="$ROOT/cli/crew"
ENV_FILE="${REHEARSAL_BACKUP_ENV:-/etc/crew/backup.env}"
TMPBASE="${REHEARSAL_BACKUP_TMPDIR:-/var/tmp}"
VERDICTS=""
ok()   { echo "ok   $1"; VERDICTS="$VERDICTS"$'\n'"ok $1"; }
fail() { echo "FAIL $1${2:+  — $2}"; VERDICTS="$VERDICTS"$'\n'"FAIL $1${2:+ — $2}"; }
skip() { echo "skip $1${2:+  — $2}"; VERDICTS="$VERDICTS"$'\n'"skip $1${2:+ — $2}"; }
t() { if [ "$2" = "$3" ]; then ok "$1"; else fail "$1" "expected [$2] got [$3]"; fi; }
TMP="$(mktemp -d)"
WORK="" RESTORE=""
# shellcheck disable=SC2317  # invoked by the EXIT trap
cleanup() {
  local rc=$?
  [ -z "$WORK" ] || sudo -n rm -rf -- "$WORK" 2>/dev/null || true
  [ -z "$RESTORE" ] || sudo -n rm -rf -- "$RESTORE" 2>/dev/null || true
  [ -z "$WORK$RESTORE" ] || echo "teardown: the scratch host and the restore removed (the drill bucket keeps its snapshot; prune ages it out)"
  rm -rf -- "$TMP"
  [ -z "${REHEARSAL_BACKUP_STATUS:-}" ] || printf '%s\n' "$VERDICTS" >>"$REHEARSAL_BACKUP_STATUS"
  trap - EXIT
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
# acrew VERB… — crew as root, on the scratch host, with the host's credentials.
acrew() {
  sudo -n env CREW_ETC_DIR="$WORK/etc" CREW_DATA_DIR="$WORK/data" CREW_FLEETS_DIR="$WORK/data/fleets" \
    CREW_HOST_STATE_DIR="$WORK/data/state" CREW_HOST_CONF="$WORK/data/host.conf" \
    CREW_BACKUP_ENV="$ENV_FILE" "$CLI" backup "$@" </dev/null
}

echo "== backup — run, restore and verify, prune and check against the drill bucket (#991)"
# --- what the leg needs ------------------------------------------------------------
if ! sudo -n true 2>/dev/null; then skip "backup: the leg ran" "needs passwordless sudo on the drill host (sudo -n)"; exit 0; fi
if ! sudo -n test -f "$ENV_FILE"; then
  skip "backup: the leg ran" "needs the drill bucket's credentials in $ENV_FILE (the PR's operator steps)"; exit 0
fi
# Not printed: a repository URL can carry a login.
repo="$(sudo -n sed -n 's/^RESTIC_REPOSITORY=//p' "$ENV_FILE" | tail -n 1)"
case "$repo" in
  *drill*) ;;
  *) skip "backup: the leg ran" "RESTIC_REPOSITORY in $ENV_FILE names no drill bucket (its URL must contain 'drill'): prune would act on this host's real backups"; exit 0 ;;
esac
if ! sudo -n sh -c 'command -v restic' >/dev/null 2>&1; then
  skip "backup: the leg ran" "needs restic on the drill host (apt-get install restic)"; exit 0
fi

# --- the scratch host: one fleet store and the scheduler history, known rows -----------
WORK="$(sudo -n mktemp -d "$TMPBASE/crew-drill-backup.XXXXXX")" \
  || { fail "backup: the scratch host is made" "sudo mktemp -d in $TMPBASE failed"; exit 0; }
# The redirect is this shell's on purpose: the seed's log is the leg's own scratch file.
# shellcheck disable=SC2024
if ! sudo -n python3 - "$WORK" "$ROOT/examples" >"$TMP/seed.out" 2>&1 <<'PY'
import os, shutil, sqlite3, sys
work, examples = sys.argv[1], sys.argv[2]
fleet = os.path.join(work, "data", "fleets", "drill")
os.makedirs(os.path.join(fleet, "store"))
os.makedirs(os.path.join(work, "data", "state", "sched"))
os.makedirs(os.path.join(work, "etc"))
for f in ("fleet.conf", "repos.txt"):
    shutil.copy(os.path.join(examples, f), fleet)
db = sqlite3.connect(os.path.join(fleet, "store", "fleet.sqlite"))
db.execute("PRAGMA journal_mode=WAL")
db.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, body TEXT)")
db.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, body TEXT)")
db.executemany("INSERT INTO events (body) VALUES (?)", [("event %d" % i,) for i in range(120)])
db.executemany("INSERT INTO messages (body) VALUES (?)", [("message %d" % i,) for i in range(7)])
db.commit(); db.close()
db = sqlite3.connect(os.path.join(work, "data", "state", "sched", "history.sqlite"))
db.execute("CREATE TABLE runs (id INTEGER PRIMARY KEY, verb TEXT)")
db.executemany("INSERT INTO runs (verb) VALUES (?)", [("tick",)] * 30)
db.commit(); db.close()
PY
then
  fail "backup: the scratch host is made" "$(tail -n 1 "$TMP/seed.out")"; exit 0
fi
# What the restore must hand back, database by database: tables and rows.
EXPECT=$'fleets/drill/store/fleet.sqlite 2 127\nstate/sched/history.sqlite 1 30'

# --- run ---------------------------------------------------------------------------------------
acrew run >"$TMP/run.out" 2>&1
RC=$?
t "backup: run exits 0" 0 "$RC"
if [ "$RC" -ne 0 ] || ! grep -qE '^backup: snapshot [0-9a-f]{8} — ' "$TMP/run.out"; then
  fail "backup: run snapshots the scratch host to the drill bucket" "$(tail -n 1 "$TMP/run.out")"
  # Every reading below stands on the snapshot: print what run said, and stop.
  sed 's/^/  run: /' "$TMP/run.out"
  exit 0
fi
ok "backup: run snapshots the scratch host to the drill bucket ($(sed -nE 's/^backup: snapshot ([0-9a-f]{8}) — .*/\1/p' "$TMP/run.out"))"

# --- restore, and its verification lines graded ---------------------------------------------------
# The dir is root's: restore refuses one another user owns.
RESTORE="$(sudo -n mktemp -d "$TMPBASE/crew-restore.XXXXXX")" \
  || { fail "backup: the restore dir is made" "sudo mktemp -d in $TMPBASE failed"; exit 0; }
acrew restore --to "$RESTORE" >"$TMP/restore.out" 2>&1
RC=$?
t "backup: restore exits 0" 0 "$RC"
[ "$RC" -eq 0 ] || sed 's/^/  restore: /' "$TMP/restore.out"
t "backup: restore names no FAIL line" 0 "$(grep -c '^FAIL' "$TMP/restore.out")"
GOT="$(sed -nE 's/^ok +([^:]+): integrity ok, ([0-9]+) tables, ([0-9]+) rows as backed up.*/\1 \2 \3/p' "$TMP/restore.out" | sort)"
t "backup: every database restored reads ok" "$(cut -d' ' -f1 <<<"$EXPECT" | paste -sd' ' -)" \
  "$(sed -nE 's/^ok +([^:]+): .*/\1/p' "$TMP/restore.out" | sort | paste -sd' ' -)"
t "backup: ...each passes integrity_check" "$(grep -c . <<<"$EXPECT")" "$(grep -c . <<<"$GOT")"
t "backup: ...with the tables and rows it was backed up with" "$EXPECT" "$GOT"
t "backup: restore says the tree verified" 1 \
  "$(grep -cx 'backup: verified — every database passes integrity_check and holds the rows it was backed up with' "$TMP/restore.out")"

# --- prune and check ----------------------------------------------------------------------------
acrew prune >"$TMP/prune.out" 2>&1
RC=$?
t "backup: prune exits 0" 0 "$RC"
[ "$RC" -eq 0 ] || sed 's/^/  prune: /' "$TMP/prune.out"
t "backup: prune applies the retention policy" 1 \
  "$(grep -cx 'backup: pruned — keeping 7 daily, 4 weekly, 6 monthly' "$TMP/prune.out")"
acrew check >"$TMP/check.out" 2>&1
RC=$?
t "backup: check exits 0" 0 "$RC"
[ "$RC" -eq 0 ] || sed 's/^/  check: /' "$TMP/check.out"
t "backup: the drill bucket checks clean" 1 "$(grep -cx 'backup: the repository checks clean' "$TMP/check.out")"

# --- the host's own record of the four --------------------------------------------------------------
acrew status --json >"$TMP/status.json" 2>/dev/null
t "backup: status records run, restore, prune and check ok" "true true true true" \
  "$(jq -r '[.status.run.ok, .status.restore.ok, .status.prune.ok, .status.check.ok] | map(tostring) | join(" ")' "$TMP/status.json" 2>/dev/null)"
t "backup: ...and the sentinel would open no backup finding" 0 \
  "$(jq -r '.findings | length' "$TMP/status.json" 2>/dev/null)"
exit 0
