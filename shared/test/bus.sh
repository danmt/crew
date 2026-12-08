#!/usr/bin/env bash
# shared/test/bus.sh — the outbox bus (#984): crew post, the box's watcher, and
# the host's collector, end to end with no box.
#
# The watcher here is the REAL shared/bin/crew-outbox-watch.sh, run locally
# over a scratch duty dir, and the collector is the REAL floor/bus.py, given a
# command that runs that script instead of `box exec` — everything between
# the exec and the store is the shipped code. The store is a scratch
# fleet.sqlite.
#
# Subjects: the post is atomic and carries no sender; the maildirs are made
# at install; a message written while no watcher ran is collected at start;
# a forged sender is ignored; an unknown type and an unauthorised role are
# rejected, acked, and replied to; a crash between append and ack stores the
# message exactly once; the event log refuses UPDATE and DELETE.
#
# The shellcheck source directive is the path from the repository root.
# shellcheck source=shared/test/lib.sh
source "$(dirname "$0")/lib.sh"

POST="$SHARED/bin/crew-post.sh"
WATCH="$SHARED/bin/crew-outbox-watch.sh"
SERVER="$ROOT/fleet-floor/server"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
# Ambient operator configuration stays out of fixture resolution.
unset CREW_CONFIG_DIR CREW_EXPECT_OPERATOR_CONFIG
export XDG_CONFIG_HOME="$TMP/xdg-empty"

# A fleet definition, so `import floor` resolves one: b1 is a builder, r1 a
# reviewer. The collector reads a member's roles from this roster line.
CONF="$TMP/conf"
mkdir -p "$CONF"
printf 'b1 claude builder\nr1 claude reviewer\n' >"$CONF/fleet.roster"
: >"$CONF/fleet.conf"
: >"$CONF/repos.txt"
export CREW_CONFIG_DIR="$CONF"
export CREW_FLOOR_STORE="$TMP/fleet.sqlite"
export PYTHONPATH="$SERVER"
export CREW_BUS_POLL_S=0.2 CREW_BUS_RESCAN_S=1

duty_of() { printf '%s/duty-%s' "$TMP" "$1"; }
post_as() { local box="$1"; shift; DUTY_DIR="$(duty_of "$box")" bash "$POST" "$@"; }
q() { python3 -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); print("\n".join("|".join("" if v is None else str(v) for v in r) for r in c.execute(sys.argv[2])))' "$CREW_FLOOR_STORE" "$1"; }
files_in() { find "$1" -mindepth 1 -maxdepth 1 -type f 2>/dev/null | n; }

# run_bus SECONDS BOX... [-- PY] — the collector over the real watcher, one per
# BOX, for SECONDS, then stopped. Optional PY runs first (a registry fixture).
cat >"$TMP/harness.py" <<'PY'
import os, sys, time
from floor import bus
secs = float(sys.argv[1]); boxes = sys.argv[2].split(","); pre = sys.argv[3]; watch = sys.argv[4]; tmp = sys.argv[5]
exec(pre)
until = os.environ.get("BUS_UNTIL", "")
b = bus.Bus(members=lambda: boxes,
            command=lambda box: ["env", "DUTY_DIR=%s/duty-%s" % (tmp, box), "bash", watch]).start()
deadline = time.time() + secs
while time.time() < deadline:
    if until and os.path.exists(until):
        time.sleep(1)   # the answer to what made it (an ACK, a REPLIED) lands
        break
    time.sleep(0.1)
b.stop()
PY
run_bus() { # SECONDS BOXES [PY]
  python3 "$TMP/harness.py" "$1" "$2" "${3:-pass}" "$WATCH" "$TMP" >/dev/null
}
# wait_bus BOXES PATH [PY] — run until PATH exists (or 20 s), so a slow CI box
# waits longer and a fast one does not wait at all.
wait_bus() { BUS_UNTIL="$2" run_bus 20 "$1" "${3:-pass}"; }

# --- crew post ----------------------------------------------------------------
id="$(post_as b1 test-ping --repo heavy-duty/crew --ref '#1' --body 'hello' --set extra=x)"
D="$(duty_of b1)"
t post-prints-the-id-it-filed yes "$([ -f "$D/outbox/new/$id" ] && echo yes || echo no)"
t post-leaves-nothing-in-tmp 0 "$(files_in "$D/outbox/tmp")"
t post-writes-one-json-object 'test-ping heavy-duty/crew #1 hello x' \
  "$(jq -r '[.type, .repo, .ref, .body, .extra] | join(" ")' "$D/outbox/new/$id")"
t post-stamps-id-and-time "$id 1" "$(jq -r '"\(.id) \(.posted_at | test("^[0-9]{4}-[0-9]{2}-[0-9]{2}T"))" | sub("true";"1")' "$D/outbox/new/$id")"
t post-carries-no-sender 0 "$(jq '[keys[] | select(. == "sender" or . == "from" or . == "box" or . == "member")] | length' "$D/outbox/new/$id")"
t post-writes-tmp-then-renames-into-new 1 \
  "$(awk '/>"\$tmp"/ {w=NR} /mv -- "\$tmp" "\$DUTY_DIR\/outbox\/new\// {if (w && NR > w) r=1} END {print r+0}' "$POST")"
t post-refuses-to-set-its-own-id 2 "$(post_as b1 test-ping --set id=x >/dev/null 2>&1; echo $?)"
t post-refuses-a-bad-type 2 "$(post_as b1 'Bad Type' >/dev/null 2>&1; echo $?)"
big="$(head -c 70000 /dev/zero | tr '\0' a)"
before="$(files_in "$D/outbox/new")"
t post-refuses-an-oversized-message 2 "$(post_as b1 test-ping --body "$big" >/dev/null 2>&1; echo $?)"
t post-oversized-reaches-nothing "$before" "$(files_in "$D/outbox/new")"
rm -f "$D/outbox/new/"*

# Atomic as observed: a reader racing 40 posts of a 50 KB body only ever finds
# whole messages in new/.
body="$(head -c 50000 /dev/zero | tr '\0' b)"
( for _ in $(seq 40); do post_as b1 test-ping --body "$body" >/dev/null; done; touch "$TMP/posted" ) &
torn=0 seen=0
while [ ! -e "$TMP/posted" ]; do
  for f in "$D/outbox/new"/*; do
    [ -f "$f" ] || continue
    seen=$((seen + 1))
    jq -e '.body | length == 50000' "$f" >/dev/null 2>&1 || torn=$((torn + 1))
    rm -f "$f"
  done
done
wait
t post-is-atomic-no-reader-sees-a-torn-message 0 "$torn"
rm -rf "$D" "$TMP/posted"

# --- the maildirs, made at install ------------------------------------------
mkdir -p "$TMP/stub"
printf '#!/bin/sh\nexit 0\n' >"$TMP/stub/gh"; chmod +x "$TMP/stub/gh"
PATH="$TMP/stub:$PATH" HOME="$TMP/inst-home" DUTY_DIR="$TMP/inst-duty" \
  bash "$SHARED/install.sh" --agent claude --role builder >/dev/null 2>&1
made=0
for b in outbox inbox; do for d in tmp new cur; do [ -d "$TMP/inst-duty/$b/$d" ] && made=$((made + 1)); done; done
t install-makes-both-maildirs 6 "$made"

# --- a startup scan collects what was posted while no watcher ran ------------
a="$(post_as b1 nope --body one)"
b="$(post_as b1 nope --body two)"
D="$(duty_of b1)"
wait_bus b1 "$D/inbox/new/$b.reply"
t scan-collects-messages-posted-while-down 2 "$(q "SELECT COUNT(*) FROM events WHERE box='b1' AND msg_id IN ('$a','$b')")"
t scan-acks-them-into-cur 2 "$(files_in "$D/outbox/cur")"
t scan-leaves-nothing-in-new 0 "$(files_in "$D/outbox/new")"

# --- an unknown type is rejected, acked and replied to ------------------------
t unknown-type-is-rejected "rejected|unknown type 'nope'" "$(q "SELECT verdict, reason FROM events WHERE msg_id='$a'")"
t unknown-type-reply-lands-in-inbox "$a rejected nope" \
  "$(jq -r '"\(.re) \(.outcome) \(.type)"' "$D/inbox/new/$a.reply" 2>/dev/null)"
t unknown-type-reply-leaves-inbox-tmp-empty 0 "$(files_in "$D/inbox/tmp")"
t reply-is-marked-delivered 0 "$(q "SELECT COUNT(*) FROM bus_replies WHERE box='b1' AND delivered_at IS NULL")"

# --- a live post arrives within seconds -------------------------------------
cat >"$TMP/live.py" <<'PY'
import os, subprocess, sys, time
from floor import bus
tmp, watch, post = sys.argv[1], sys.argv[2], sys.argv[3]
duty = tmp + "/duty-b1"
b = bus.Bus(members=lambda: ["b1"], command=lambda box: ["env", "DUTY_DIR=" + duty, "bash", watch]).start()
time.sleep(2)   # the watcher is up and idle
t0 = time.time()
mid = subprocess.run(["env", "DUTY_DIR=" + duty, "bash", post, "nope", "--body", "live"],
                     capture_output=True, text=True).stdout.strip()
while time.time() - t0 < 20 and not os.path.exists(duty + "/outbox/cur/" + mid):
    time.sleep(0.05)
b.stop()
print("fast" if time.time() - t0 < 5 else "slow %.1fs" % (time.time() - t0))
PY
t live-post-is-collected-within-seconds fast "$(python3 "$TMP/live.py" "$TMP" "$WATCH" "$POST" | tail -1)"

# --- a forged sender is ignored ---------------------------------------------
f="$(post_as b1 nope --set sender=r1 --set from=r1 --set box=r1 --set role=reviewer)"
wait_bus b1 "$D/outbox/cur/$f"
t forged-sender-is-stored-as-the-real-box "b1|builder" "$(q "SELECT box, roles FROM events WHERE msg_id='$f'")"
t forged-sender-is-kept-in-the-payload-verbatim r1 \
  "$(q "SELECT payload FROM events WHERE msg_id='$f'" | jq -r .sender)"
t forged-sender-owes-no-reply-to-the-claimed-box 0 "$(q "SELECT COUNT(*) FROM bus_replies WHERE box='r1'")"

# --- per-role authority -----------------------------------------------------
REG='bus.register_type("test-ping", roles=["reviewer"], required=["ref"])'
u="$(post_as b1 test-ping --ref '#2')"
ok_r="$(post_as r1 test-ping --ref '#3')"
miss="$(post_as r1 test-ping)"
R="$(duty_of r1)"
wait_bus b1,r1 "$R/inbox/new/$miss.reply" "$REG"
t unauthorised-role-is-rejected "rejected|role builder may not send 'test-ping' (allowed: reviewer)" \
  "$(q "SELECT verdict, reason FROM events WHERE msg_id='$u'")"
t unauthorised-role-is-acked yes "$([ -f "$D/outbox/cur/$u" ] && echo yes || echo no)"
t unauthorised-role-gets-a-reply-saying-why rejected "$(jq -r .outcome "$D/inbox/new/$u.reply" 2>/dev/null)"
t authorised-role-is-accepted "accepted|r1|reviewer" "$(q "SELECT verdict, box, roles FROM events WHERE msg_id='$ok_r'")"
t accepted-message-owes-no-reply 0 "$(q "SELECT COUNT(*) FROM bus_replies WHERE name='$ok_r.reply'")"
t schema-required-field-is-enforced "rejected|'test-ping' requires ref" "$(q "SELECT verdict, reason FROM events WHERE msg_id='$miss'")"
t registry-is-empty-at-launch 0 "$(python3 -c 'from floor import bus; print(len(bus.TYPES))')"

# --- malformed bodies are rejected, not dropped ------------------------------
printf 'not json\n' >"$D/outbox/new/manual.1"
printf '[1,2]\n' >"$D/outbox/new/manual.2"
printf '{"repo":"x"}\n' >"$D/outbox/new/manual.3"
wait_bus b1 "$D/outbox/cur/manual.3"
t malformed-bodies-are-rejected-with-a-reason "not JSON|not a JSON object|no type" \
  "$(q "SELECT reason FROM events WHERE msg_id LIKE 'manual.%' ORDER BY msg_id" | paste -sd'|')"

# --- exactly once across a crash between append and ack ----------------------
# The host stored the message and died before it acked: the row is there and
# the file is still in new/. The next watcher re-sends it; it is not stored again.
c="$(post_as b1 nope --body crash)"
python3 -c '
import sys
from floor import bus
raw = open(sys.argv[1], "rb").read()
print(bus.collect("b1", sys.argv[2], raw, roles=["builder"]))' "$D/outbox/new/$c" "$c" >/dev/null
t crash-left-the-message-in-new yes "$([ -f "$D/outbox/new/$c" ] && echo yes || echo no)"
wait_bus b1 "$D/outbox/cur/$c"
t crash-message-is-stored-exactly-once 1 "$(q "SELECT COUNT(*) FROM events WHERE box='b1' AND msg_id='$c'")"
t crash-message-is-acked-on-the-resend yes "$([ -f "$D/outbox/cur/$c" ] && echo yes || echo no)"
t crash-reply-is-owed-once 1 "$(q "SELECT COUNT(*) FROM bus_replies WHERE name='$c.reply'")"
t collect-twice-reports-a-duplicate "rejected False" \
  "$(python3 -c '
from floor import bus
v, r, new = bus.collect("b1", "'"$c"'", b"{}", roles=["builder"])
print(v, new)')"

# --- the event log is append-only --------------------------------------------
rows="$(q "SELECT COUNT(*) FROM events")"
upd="$(python3 -c '
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
try:
    c.execute("UPDATE events SET box=\"r1\""); c.commit(); print("updated")
except sqlite3.DatabaseError as e:
    print(e)' "$CREW_FLOOR_STORE")"
t event-log-refuses-update "events is append-only" "$upd"
del="$(python3 -c '
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
try:
    c.execute("DELETE FROM events"); c.commit(); print("deleted")
except sqlite3.DatabaseError as e:
    print(e)' "$CREW_FLOOR_STORE")"
t event-log-refuses-delete "events is append-only" "$del"
t event-log-kept-every-row "$rows" "$(q "SELECT COUNT(*) FROM events")"
t event-log-sender-never-rewritten 0 "$(q "SELECT COUNT(*) FROM events WHERE box='r1' AND msg_id='$f'")"

# --- replies from the engine ------------------------------------------------
python3 -c 'from floor import bus; bus.reply("b1", "engine.1", "{\"outcome\":\"done\"}")'
wait_bus b1 "$D/inbox/new/engine.1"
t engine-reply-lands-in-inbox-new "done" "$(jq -r .outcome "$D/inbox/new/engine.1" 2>/dev/null)"
mv "$D/inbox/new/engine.1" "$D/inbox/cur/engine.1"
python3 -c '
import sqlite3, sys
c = sqlite3.connect(sys.argv[1]); c.execute("UPDATE bus_replies SET delivered_at=NULL WHERE name=\"engine.1\""); c.commit()' "$CREW_FLOOR_STORE"
run_bus 4 b1
t engine-reply-already-read-is-not-put-back no "$([ -e "$D/inbox/new/engine.1" ] && echo yes || echo no)"
t engine-reply-redelivery-is-marked-delivered 1 "$(q "SELECT COUNT(*) FROM bus_replies WHERE name='engine.1' AND delivered_at IS NOT NULL")"

# --- the watcher refuses names outside the maildir ---------------------------
printf 'REPLY ../escape %s\nACK ../../etc\n' "$(printf x | base64)" \
  | DUTY_DIR="$TMP/duty-w" timeout 5 bash "$WATCH" >/dev/null 2>&1
t watcher-refuses-a-path-in-a-reply-name no "$([ -e "$TMP/duty-w/inbox/escape" ] || [ -e "$TMP/duty-w/escape" ] && echo yes || echo no)"
t watcher-makes-its-maildirs 6 "$(find "$TMP/duty-w/outbox" "$TMP/duty-w/inbox" -mindepth 1 -maxdepth 1 -type d | n)"

# --- the door: the host enters the box only through box_exec -----------------
t collector-uses-the-one-door 1 "$(grep -c 'return box_exec(box, "bash", "-lc", WATCH_SCRIPT)' "$SERVER/floor/bus.py")"
t collector-spells-no-raw-box-exec 0 "$(grep -cE '"box", *"exec"' "$SERVER/floor/bus.py")"

suite_finish
