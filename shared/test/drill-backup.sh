#!/usr/bin/env bash
# shared/test/drill-backup.sh — the `backup` drill leg (#991), offline.
#
# drill/rehearsal-backup.sh is driven with the real cli/crew against stubs that
# log every call: sudo (passwordless unless SUDO_RC says otherwise; runs the
# command as this user, so crew's ownership checks hold for the fixture's
# backup.env) and restic (snapshots as directory copies under a local "bucket",
# told to fail or damage by env). No real host, no real bucket, no root. Each
# case reads the leg's verdict lines, what it asked restic for, and what it
# left behind.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=shared/test/lib.sh
source "$HERE/lib.sh"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
unset CREW_CONFIG_DIR CREW_EXPECT_OPERATOR_CONFIG
unset CREW_BACKUP_ENV CREW_FLEET
export XDG_CONFIG_HOME="$TMP/xdg-empty"
mkdir -p "$XDG_CONFIG_HOME"
LEG="$ROOT/drill/rehearsal-backup.sh"
SECRET="sekrit-Zx81Qw"

BIN="$TMP/bin"; mkdir -p "$BIN"
export LOG="$TMP/calls"
cat >"$BIN/sudo" <<'EOF'
#!/usr/bin/env bash
echo "sudo $*" >>"$LOG"
[ "${1:-}" = -n ] && shift
[ "${1:-}" = true ] && exit "${SUDO_RC:-0}"
[ "${SUDO_RC:-0}" -eq 0 ] || { echo "sudo: a password is required" >&2; exit 1; }
# NO_RESTIC: root's PATH has no restic (this suite's own PATH may well have one).
[ -z "${NO_RESTIC:-}" ] || [ "$*" != "sh -c command -v restic" ] || exit 1
exec "$@"
EOF
cat >"$BIN/restic" <<'EOF'
#!/usr/bin/env bash
# A stub restic: snapshots are directory copies under $RESTIC_REPOSITORY's path.
set -u
echo "restic $*" >>"$LOG"
repo="${RESTIC_REPOSITORY#*:}"
[ -r "${RESTIC_PASSWORD_FILE:-/nonexistent}" ] || { echo "Fatal: no password" >&2; exit 1; }
sub="$1"; shift
case " ${STUB_FAIL:-} " in *" $sub "*) echo "Fatal: $sub refused for key ${AWS_SECRET_ACCESS_KEY:-}" >&2; exit 1 ;; esac
case "$sub" in
  cat) [ -f "$repo/config" ] || { echo "Fatal: repository does not exist" >&2; exit 10; } ;;
  init) mkdir -p "$repo/snapshots" && echo stub >"$repo/config" && echo "created restic repository" ;;
  backup)
    id="$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n')"
    d="$repo/snapshots/$(printf '%04d' "$(find "$repo/snapshots" -mindepth 1 -maxdepth 1 -type d | wc -l)")-$id"
    mkdir -p "$d" && cp -a . "$d/"
    printf '{"message_type":"summary","snapshot_id":"%s"}\n' "$id" ;;
  restore)
    target=""
    while [ "$#" -gt 0 ]; do case "$1" in --target) target="$2"; shift 2 ;; *) shift ;; esac; done
    d="$(find "$repo/snapshots" -mindepth 1 -maxdepth 1 -type d | sort | tail -n 1)"
    [ -n "$d" ] || { echo "Fatal: no snapshot" >&2; exit 1; }
    cp -a "$d/." "$target/"
    # STUB_DAMAGE: the restore loses rows, as a torn upload would.
    [ -z "${STUB_DAMAGE:-}" ] || python3 -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute("DELETE FROM events WHERE id > 100"); c.commit()' \
      "$target/fleets/drill/store/fleet.sqlite" ;;
  snapshots) echo '[]' ;;
  forget|prune|check) echo "$sub ok" ;;
  *) echo "stub restic: unknown $sub" >&2; exit 1 ;;
esac
EOF
chmod +x "$BIN/sudo" "$BIN/restic"

# The operator's configuration, as the PR's operator steps write it (here the
# caller's own, mode 600, as crew requires of root's on the real host).
ETCF="$TMP/etc-crew"; mkdir -p "$ETCF"
printf 'drill-password\n' >"$ETCF/backup.password"
writeenv() { # REPOSITORY
  printf 'RESTIC_REPOSITORY=%s\nRESTIC_PASSWORD_FILE=%s\nAWS_ACCESS_KEY_ID=keyid\nAWS_SECRET_ACCESS_KEY=%s\nRESTIC_CACHE_DIR=%s\n' \
    "$1" "$ETCF/backup.password" "$SECRET" "$TMP/restic-cache" >"$ETCF/backup.env"
  chmod 600 "$ETCF/backup.env" "$ETCF/backup.password"
}

# leg — one run of the leg; its output in OUT, its rc in RC, its status
# channel in STATUS, every stub call in $LOG.
leg() {
  : >"$LOG"; STATUS="$TMP/status"; : >"$STATUS"
  rm -rf "$TMP/scratch"; mkdir -p "$TMP/scratch"
  OUT="$(PATH="$BIN:$PATH" REHEARSAL_BACKUP_ENV="$ETCF/backup.env" REHEARSAL_BACKUP_TMPDIR="$TMP/scratch" \
    REHEARSAL_BACKUP_STATUS="$STATUS" bash "$LEG" 2>&1)"
  RC=$?
}
restic_subs() { sed -n 's/^restic \([a-z]*\).*/\1/p' "$LOG" | paste -sd' ' -; }

# --- a green drill ------------------------------------------------------------------
BUCKET="$TMP/bucket-drill"
writeenv "local:$BUCKET"
leg
t backup-leg-green-exits-0 0 "$RC"
[ -z "${SHOW_LEG:-}" ] || printf "%s\n" "$OUT"
t backup-leg-green-no-fail 0 "$(grep -c '^FAIL' "$STATUS" || true)"
t backup-leg-green-no-skip 0 "$(grep -c '^skip' "$STATUS" || true)"
t backup-leg-green-run-reading 1 "$(grep -cE '^ok backup: run snapshots the scratch host to the drill bucket \([0-9a-f]{8}\)$' "$STATUS")"
t backup-leg-green-every-db-ok 1 "$(grep -cx 'ok backup: every database restored reads ok' "$STATUS")"
t backup-leg-green-rows-as-backed-up 1 "$(grep -cx 'ok backup: ...with the tables and rows it was backed up with' "$STATUS")"
t backup-leg-green-prune 1 "$(grep -cx 'ok backup: prune applies the retention policy' "$STATUS")"
t backup-leg-green-check 1 "$(grep -cx 'ok backup: the drill bucket checks clean' "$STATUS")"
t backup-leg-green-status-records-the-four 1 "$(grep -cx 'ok backup: status records run, restore, prune and check ok' "$STATUS")"
t backup-leg-green-no-finding 1 "$(grep -cx 'ok backup: ...and the sentinel would open no backup finding' "$STATUS")"
# The order an operator runs them: run (opening the repository first), restore, prune, check.
t backup-leg-green-restic-in-order "cat init backup restore forget prune check" "$(restic_subs)"
# As root, every verb, with the host's credentials and a scratch host.
t backup-leg-every-crew-call-is-sudo-n 5 "$(grep -cE "^sudo -n env CREW_ETC_DIR=$TMP/scratch/crew-drill-backup\.[A-Za-z0-9]{6}/etc .* CREW_BACKUP_ENV=$ETCF/backup.env $ROOT/cli/crew backup (run|restore|prune|check|status)( |$)" "$LOG")"
t backup-leg-restores-into-a-root-mktemp-dir 1 \
  "$(grep -cE "^sudo -n mktemp -d $TMP/scratch/crew-restore\.XXXXXX$" "$LOG")"
t backup-leg-restore-to-that-dir 1 \
  "$(grep -cE "crew backup restore --to $TMP/scratch/crew-restore\.[A-Za-z0-9]{6}$" "$LOG")"
t backup-leg-snapshot-reached-the-bucket 1 "$(find "$BUCKET/snapshots" -mindepth 1 -maxdepth 1 -type d | wc -l | tr -d ' ')"
t backup-leg-snapshot-holds-the-seeded-store 1 \
  "$(find "$BUCKET/snapshots" -path '*/fleets/drill/store/fleet.sqlite' | grep -c .)"
t backup-leg-removes-its-scratch 0 "$(find "$TMP/scratch" -mindepth 1 | grep -c . || true)"
t backup-leg-says-what-it-removed 1 "$(grep -c '^teardown: the scratch host and the restore removed' <<<"$OUT")"
t backup-leg-never-prints-the-secret 0 "$(grep -c "$SECRET" <<<"$OUT"; true)"
t backup-leg-never-prints-the-repository 0 "$(grep -c "$BUCKET" <<<"$OUT"; true)"
# A second round against the same bucket: the repository is opened, not made again.
leg
t backup-leg-second-round-green 0 "$(grep -c '^FAIL' "$STATUS" || true)"
t backup-leg-second-round-opens-the-repository "cat backup restore forget prune check" "$(restic_subs)"

# --- the verification graded: a restore that lost rows ---------------------------------
STUB_DAMAGE=1 leg
t backup-leg-damaged-restore-exits-0 0 "$RC"
t backup-leg-damaged-restore-exit-is-red 1 "$(grep -c '^FAIL backup: restore exits 0' "$STATUS")"
t backup-leg-damaged-restore-names-the-fail-line 1 "$(grep -c '^FAIL backup: restore names no FAIL line' "$STATUS")"
t backup-leg-damaged-restore-rows-differ 1 "$(grep -c '^FAIL backup: ...with the tables and rows it was backed up with' "$STATUS")"
t backup-leg-damaged-restore-prints-crews-lines 1 "$(grep -c '^  restore: FAIL  fleets/drill/store/fleet.sqlite: row counts differ from the backup in events (120, restored 100)$' <<<"$OUT")"
t backup-leg-damaged-restore-still-prunes-and-checks "cat backup restore forget prune check" "$(restic_subs)"
t backup-leg-damaged-restore-status-is-red 1 "$(grep -c '^FAIL backup: status records run, restore, prune and check ok' "$STATUS")"

# --- a run that fails stops the leg -------------------------------------------------------
rm -rf "$BUCKET"
STUB_FAIL=backup leg
t backup-leg-failed-run-is-red 1 "$(grep -c '^FAIL backup: run snapshots the scratch host to the drill bucket' "$STATUS")"
t backup-leg-failed-run-restores-nothing "cat init backup" "$(restic_subs)"
t backup-leg-failed-run-prints-what-run-said 1 "$(grep -c '^  run: crew: backup run: restic backup failed' <<<"$OUT")"
t backup-leg-failed-run-masks-the-secret 0 "$(grep -c "$SECRET" <<<"$OUT"; true)"
t backup-leg-failed-run-removes-its-scratch 0 "$(find "$TMP/scratch" -mindepth 1 | grep -c . || true)"

# --- prune and check fail on their own -------------------------------------------------------
rm -rf "$BUCKET"
STUB_FAIL=prune leg
t backup-leg-failed-prune-is-red 1 "$(grep -c '^FAIL backup: prune exits 0' "$STATUS")"
t backup-leg-failed-prune-still-checks 1 "$(grep -cx 'ok backup: the drill bucket checks clean' "$STATUS")"
STUB_FAIL=check leg
t backup-leg-failed-check-is-red 1 "$(grep -c '^FAIL backup: the drill bucket checks clean' "$STATUS")"
t backup-leg-failed-check-restore-still-green 1 "$(grep -cx 'ok backup: ...with the tables and rows it was backed up with' "$STATUS")"

# --- the same leg against the real restic and a local repository, when there is one ---------
REAL_RESTIC="$(command -v restic 2>/dev/null || true)"
[ "${CREW_TEST_RESTIC:-}" != stub ] || REAL_RESTIC=""
if [ -n "$REAL_RESTIC" ]; then
  echo "drill-backup: the real-restic case runs $("$REAL_RESTIC" version | head -n 1)"
  RB="$TMP/bin-real"; mkdir -p "$RB"; cp "$BIN/sudo" "$RB/sudo"; ln -s "$REAL_RESTIC" "$RB/restic"
  writeenv "local:$TMP/bucket-drill-real"
  BIN="$RB" leg
  t backup-leg-real-restic-no-fail 0 "$(grep -c '^FAIL' "$STATUS" || true)"
  t backup-leg-real-restic-every-reading-ok 14 "$(grep -c '^ok ' "$STATUS")"
  [ "$(grep -c '^FAIL' "$STATUS")" -eq 0 ] || printf '%s\n' "$OUT"
  writeenv "local:$BUCKET"
else
  echo "drill-backup: no real restic (none on PATH, or CREW_TEST_RESTIC=stub) — the real-restic case is skipped; the stub cases ran"
fi

# --- what the leg needs: each missing one is one skip, and nothing runs -------------------------
SUDO_RC=1 leg
t backup-leg-no-sudo-skips "skip backup: the leg ran — needs passwordless sudo on the drill host (sudo -n)" "$(grep . "$STATUS")"
t backup-leg-no-sudo-exits-0 0 "$RC"
mv "$ETCF/backup.env" "$ETCF/backup.env.off"
leg
t backup-leg-no-credentials-skips "skip backup: the leg ran — needs the drill bucket's credentials in $ETCF/backup.env (the PR's operator steps)" "$(grep . "$STATUS")"
mv "$ETCF/backup.env.off" "$ETCF/backup.env"
writeenv "s3:https://fsn1.your-objectstorage.com/crew-prod/crew"
leg
t backup-leg-a-non-drill-repository-skips 1 "$(grep -c "^skip backup: the leg ran — RESTIC_REPOSITORY in $ETCF/backup.env names no drill bucket" "$STATUS")"
t backup-leg-a-non-drill-repository-calls-no-restic "" "$(restic_subs)"
t backup-leg-a-non-drill-repository-is-not-printed 0 "$(grep -c 'crew-prod' <<<"$OUT"; true)"
t backup-leg-a-non-drill-repository-runs-no-crew 0 "$(grep -c 'cli/crew' "$LOG"; true)"
writeenv "local:$BUCKET"
NO_RESTIC=1 leg
t backup-leg-no-restic-skips 1 "$(grep -c '^skip backup: the leg ran — needs restic on the drill host' "$STATUS")"
t backup-leg-no-restic-runs-no-crew 0 "$(grep -c 'cli/crew' "$LOG"; true)"

suite_finish
