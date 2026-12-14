#!/usr/bin/env python3
"""#898 and #899 on the floor, with no fleet: a member's intent as the floor
reads it, the CLI verb each lifecycle action runs, the state laid over a
unit, a roster removal refused for a member on duty, and the health window
the store serves from its one row per change.
"""

import os
import shutil
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="crew-member-state-")
CONF = os.path.join(TMP, "config")
os.environ["CREW_CONFIG_DIR"] = CONF
os.environ["CREW_FLOOR_STORE"] = os.path.join(TMP, "fleet.sqlite")
os.makedirs(os.path.join(CONF, "store"))
with open(os.path.join(CONF, "fleet.roster"), "w") as f:
    f.write("mm-a claude builder\nmm-b claude reviewer\n")
for name in ("fleet.conf",):
    open(os.path.join(CONF, name), "w").close()

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "server"))
from floor import intent, member, store, units  # noqa: E402  (env and sys.path first)
from floor import roster as froster  # noqa: E402

failures = []
passed = 0


def t(name, want, got):
    global passed
    if want == got:
        passed += 1
        print("ok   member: " + name)
    else:
        failures.append(name)
        print("FAIL member: %s  — expected [%r] got [%r]" % (name, want, got))


def write(rel, text):
    path = os.path.join(CONF, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


try:
    # --- intent, as the CLI writes it -----------------------------------------
    t("no file is on duty", "on-duty", intent.read("mm-a")["intent"])
    write("store/intent/mm-a", "stopped 2026-11-27T10:00:00Z floor:dan stopping\n")
    r = intent.read("mm-a")
    t("a stop mid-run reads stopping", ("stopped", True, "2026-11-27T10:00:00Z"), (r["intent"], r["stopping"], r["since"]))
    t("...and says it is finishing its run", "stopping by operator — finishing its run, then stopped", intent.note(r))
    write("store/intent/mm-a", "off-duty 2026-11-27T10:00:00Z op logout\n")
    r = intent.read("mm-a")
    t("off duty keeps its logout flag", ("off-duty", True, False), (r["intent"], r["logout"], r["stopping"]))
    # A re-stage it owes (#1014, #1028 r8 C), whatever the hold — and on duty
    # too, through restage_note() — word for word the CLI's.
    write("store/restage-owed/mm-a", "owed\nthe sync failed\n2\n1700000000\n")
    r = intent.read("mm-a")
    t("an owed re-stage is said with its failures", "re-stage owed — failed 2 time(s) in a row: the sync failed", intent.restage_note(r))
    t("...beside the operator's hold", "off duty — Hire puts it back · re-stage owed — failed 2 time(s) in a row: the sync failed", intent.note(r))
    write("store/restage-owed/mm-a", "failed\nits repos.txt was changed\n")
    t("a failed one says why", "re-stage failed — its repos.txt was changed", intent.restage_note(intent.read("mm-a")))
    os.remove(os.path.join(CONF, "store/restage-owed/mm-a"))
    t("none owed says nothing", "", intent.restage_note(intent.read("mm-a")))
    write("store/intent/mm-a", "garbled\n")
    t("an unknown word holds, as stopped", "stopped", intent.read("mm-a")["intent"])
    os.remove(os.path.join(CONF, "store/intent/mm-a"))
    write("store/paused/mm-a", "2026-11-01T00:00:00Z\n")
    t("the pre-#898 pause marker reads as stopped", "stopped", intent.read("mm-a")["intent"])
    os.remove(os.path.join(CONF, "store/paused/mm-a"))
    write("store/logout/mm-a.agent", "2026-11-27T10:00:00Z applied\n")
    write("store/logout/mm-a.tg", "2026-11-27T10:00:00Z owed\n")
    t("the removed logins, in service order", ["agent", "tg"], intent.logged_out("mm-a"))
    write("store/waiting/mm-a", "o/r#7 o/r#9\n")
    t("the items waiting on a person", "o/r#7 o/r#9", intent.waiting("mm-a"))

    # --- the verb each action runs --------------------------------------------
    t("Stop is crew stop", (["stop", "mm-a"], ""), member.argv_for("power-off", "mm-a", {}))
    t("Stop with the box ticked is --force", ["stop", "mm-a", "--force"], member.argv_for("power-off", "mm-a", {"force": True})[0])
    t("...only a true force forces", ["stop", "mm-a"], member.argv_for("power-off", "mm-a", {"force": "yes"})[0])
    t("force-stop is crew stop --force", ["stop", "mm-a", "--force"], member.argv_for("force-stop", "mm-a", {})[0])
    t("Start is crew start", ["start", "mm-a"], member.argv_for("power-on", "mm-a", {})[0])
    t("Pause is crew pause", ["pause", "mm-a"], member.argv_for("pause", "mm-a", {})[0])
    t("Unhire with logout", ["unhire", "mm-a", "--logout"], member.argv_for("unhire", "mm-a", {"logout": True})[0])
    t("Logout names its service", ["logout", "mm-a", "agent"], member.argv_for("logout", "mm-a", {"service": "agent"})[0])
    t("...and refuses another", (None, "the service is gh, agent or tg"), member.argv_for("logout", "mm-a", {"service": "x; rm"}))
    # #1013: the orders on one task, and the no-new-claims hold.
    t("Park is crew park", ["park", "mm-a"], member.argv_for("park", "mm-a", {})[0])
    t("Park names its claim", ["park", "mm-a", "o/r#5"], member.argv_for("park", "mm-a", {"ref": "o/r#5"})[0])
    t("Cancel with force", ["cancel", "mm-a", "o/r#5", "--force"], member.argv_for("cancel", "mm-a", {"ref": "o/r#5", "force": True})[0])
    t("Unpark never forces", ["unpark", "mm-a", "o/r#5"], member.argv_for("unpark", "mm-a", {"ref": "o/r#5", "force": True})[0])
    t("Finish is crew finish", ["finish", "mm-a"], member.argv_for("finish", "mm-a", {})[0])
    t("...a claim that is not owner/repo#N is refused", (None, "the claim is owner/repo#N"), member.argv_for("cancel", "mm-a", {"ref": "o/r#5; rm"}))
    t("...an order runs under the member deadline", member.MEMBER_TIMEOUT_S, member._deadline("cancel"))
    from floor import queue as fqueue
    tdir = os.path.join(CONF, "store", "tasks")
    os.makedirs(tdir, exist_ok=True)
    with open(os.path.join(tdir, "mm-a.parked"), "w") as f:
        f.write("o/r#5 2026-12-01T00:00:00Z op\no/r#6 2026-12-03T12:00:00Z op\nbroken\n")
    import calendar as _cal
    now = _cal.timegm((2026, 12, 5, 0, 0, 0))
    items = fqueue.parked_items(now=now, fleets=[("f1", CONF)])
    t("Needs you names a claim parked over 3 days, only it", ["mm-a:o/r#5"], [i["ref"] for i in items])
    t("...with its days and both ways out", True, "for 4 days" in items[0]["title"] and "crew unpark mm-a o/r#5" in items[0]["title"]
      and "crew cancel mm-a o/r#5" in items[0]["title"])
    t("...offering Unpark and Cancel", ["unpark", "cancel"], items[0]["actions"])
    t("...linking the issue", "https://github.com/o/r/issues/5", items[0]["url"])
    t("...and nothing for a fleet with none parked", [], fqueue.parked_items(now=now, fleets=[("f2", os.path.join(TMP, "none"))]))
    # Review round 1: --abort, a whole-string match, a stuck order, the note.
    t("Abort withdraws an order", ["park", "mm-a", "--abort"], member.argv_for("park", "mm-a", {"abort": True})[0])
    t("...abort wins over force", ["cancel", "mm-a", "--abort"], member.argv_for("cancel", "mm-a", {"abort": True, "force": True})[0])
    t("...a claim with a trailing newline is refused", (None, "the claim is owner/repo#N"), member.argv_for("park", "mm-a", {"ref": "o/r#5\n"}))
    with open(os.path.join(tdir, "mm-a.order"), "w") as f:
        f.write("cancel o/r#6 2026-12-04T00:00:00Z op 0\n")
    with open(os.path.join(tdir, "mm-a.fails"), "w") as f:
        f.write("2\n")
    t("Needs you leaves an order under its failure mark", [], fqueue.order_items(fleets=[("f1", CONF)]))
    with open(os.path.join(tdir, "mm-a.fails"), "w") as f:
        f.write("3\n")
    oi = fqueue.order_items(fleets=[("f1", CONF)])
    t("...and names one failed 3 times, with its abort", ["mm-a:o/r#6"], [i["ref"] for i in oi])
    t("...its way out said", True, "crew cancel mm-a --abort" in oi[0]["title"])
    tk = intent.tasks("mm-a")
    t("The member's orders are read", {"hold": False, "parked": ["o/r#5", "o/r#6"], "order": "cancel o/r#6", "fails": 3, "unstaged": False}, tk)
    t("...and said in one line", "cancelling o/r#6 — 3 failed attempt(s) · parked: o/r#5", intent.tasks_note(tk))
    os.makedirs(os.path.join(CONF, "store", "hold"), exist_ok=True)
    open(os.path.join(CONF, "store", "hold", "mm-a"), "w").close()
    u = units.apply_member_state(dict(units.unit_defaults(), box="mm-a", state="idle", note=""),
                                 {"intent": "on-duty", "since": "", "actor": "", "stopping": False, "logout": False}, "running")
    t("...on the member's unit, after what else it says", True,
      u["note"].endswith(" · no new claims — it finishes what it holds; Start lifts it · cancelling o/r#6 — 3 failed attempt(s) · parked: o/r#5"))
    # Round 2: the cap is the fleet's TASK_ORDER_MAX_FAILS, and orders that
    # could not be staged are said, and in Needs you at the cap.
    with open(os.path.join(CONF, "fleet.conf"), "a") as f:
        f.write("\nTASK_ORDER_MAX_FAILS=5\n")
    t("Needs you reads the fleet's cap", [], fqueue.order_items(fleets=[("f1", CONF)]))
    with open(os.path.join(tdir, "mm-a.fails"), "w") as f:
        f.write("5\n")
    t("...and names the order at it", ["mm-a:o/r#6"], [i["ref"] for i in fqueue.order_items(fleets=[("f1", CONF)])])
    with open(os.path.join(tdir, "mm-a.unstaged"), "w") as f:
        f.write("2\n")
    t("An unstaged member under the cap is not in Needs you", ["mm-a:o/r#6"], [i["ref"] for i in fqueue.order_items(fleets=[("f1", CONF)])])
    with open(os.path.join(tdir, "mm-a.unstaged"), "w") as f:
        f.write("5\n")
    t("...at it, it is", ["mm-a:o/r#6", "mm-a:unstaged"], sorted(i["ref"] for i in fqueue.order_items(fleets=[("f1", CONF)])))
    t("...and its note says so", True, intent.tasks_note(intent.tasks("mm-a")).endswith("its task orders are NOT staged — held until they are"))
    with open(os.path.join(CONF, "fleet.conf")) as f:
        conf = f.read().replace("\nTASK_ORDER_MAX_FAILS=5\n", "")
    with open(os.path.join(CONF, "fleet.conf"), "w") as f:
        f.write(conf)
    # Round 3: a crontab the host holds paused for the orders is not offered a
    # Resume, and says why; the cap comes from fleet.defaults.conf, an
    # `export` assignment read as the CLI reads it.
    t("Orders it could not stage hold it", True, intent.task_hold("mm-a").startswith("its task orders could not be staged"))
    os.remove(os.path.join(tdir, "mm-a.unstaged"))
    with open(os.path.join(tdir, "mm-a.fails"), "w") as f:
        f.write("1\n")
    t("An order under way holds it", "the cancel of o/r#6 is under way — the host tick finishes it, then resumes it", intent.task_hold("mm-a"))
    u = units.apply_member_state(dict(units.unit_defaults(), box="mm-a", state="offline", paused=True,
                                      note="paused by operator — resume from the console"),
                                 {"intent": "on-duty", "since": "", "actor": "", "stopping": False, "logout": False}, "running")
    t("...its unit says the host holds it, not the operator", True,
      u["note"].startswith("paused by the host for its task orders: the cancel of o/r#6 is under way"))
    t("...and carries why, for the console's Held", "the cancel of o/r#6 is under way — the host tick finishes it, then resumes it", u["task_hold"])
    with open(os.path.join(tdir, "mm-a.fails"), "w") as f:
        f.write("3\n")
    t("Failed to the cap it holds nothing (Needs you has it)", "", intent.task_hold("mm-a"))
    t("The cap is fleet.defaults.conf's", 3, intent.order_max_fails(CONF))
    with open(os.path.join(CONF, "fleet.conf"), "a") as f:
        f.write("\nexport TASK_ORDER_MAX_FAILS='4'\n")
    t("...an exported fleet.conf value over it", 4, intent.order_max_fails(CONF))
    with open(os.path.join(CONF, "fleet.conf")) as f:
        conf = f.read().replace("\nexport TASK_ORDER_MAX_FAILS='4'\n", "")
    with open(os.path.join(CONF, "fleet.conf"), "w") as f:
        f.write(conf)
    with open(os.path.join(tdir, "mm-a.unboard"), "w") as f:
        f.write("o/r#5 2026-12-04T00:00:00Z op 2\no/r#7 2026-12-04T00:00:00Z op 3\n")
    t("An unpark's board half failed to the cap is in Needs you", ["mm-a:unpark:o/r#7"],
      [i["ref"] for i in fqueue.order_items(fleets=[("f1", CONF)]) if i["kind"] == "unpark-board"])
    for fn in ("mm-a.order", "mm-a.fails", "mm-a.parked", "mm-a.unboard"):
        os.remove(os.path.join(tdir, fn))
    os.remove(os.path.join(CONF, "store", "hold", "mm-a"))

    # --- the state laid over a unit -------------------------------------------
    base = dict(units.unit_defaults(), box="mm-a", state="idle", note="")
    on = {"intent": "on-duty", "since": "", "actor": "", "stopping": False, "logout": False}
    u = units.apply_member_state(dict(base), on, "running")
    t("no agent login: AUTH BLOCKED, said why", True, u["note"].startswith("AUTH BLOCKED — no agent login (removed by the operator)"))
    t("...its status is auth", "auth", u["status"])
    os.remove(os.path.join(CONF, "store/logout/mm-a.agent"))
    os.remove(os.path.join(CONF, "store/logout/mm-a.tg"))
    u = units.apply_member_state(dict(base), on, "running")
    t("an idle member with an item waiting on a person says so", "waiting on a human — o/r#7 o/r#9", u["note"])
    t("...its status is waiting", "waiting", u["status"])
    os.remove(os.path.join(CONF, "store/waiting/mm-a"))
    write("store/unstaged/mm-a", "o/other\n")
    u = units.apply_member_state(dict(base), on, "running")
    t("an idle member staged without a repository says unstaged", True, u["note"].startswith("unstaged — its box was staged without o/other"))
    os.remove(os.path.join(CONF, "store/unstaged/mm-a"))
    stopping = dict(on, intent="stopped", stopping=True)
    u = units.apply_member_state(dict(base, cur={"start": 1, "key": "k"}), stopping, "running")
    t("a stopping member still running its run is working, with the hold", ("working", "stopping by operator — finishing its run, then stopped"), (u["state"], u["note"]))
    u = units.apply_member_state(dict(base, state="asleep"), dict(on, intent="stopped"), "stopped")
    t("a stopped member is held, never asleep", ("held", "held"), (u["state"], u["status"]))
    u = units.apply_member_state(dict(base, state="working", lock={"stuck": True}), on, "running")
    t("a stuck run is its own status", "stuck", u["status"])

    # --- a roster removal --------------------------------------------------------
    write("store/staged/mm-b.bench", "x\n")
    keep_a = [{"box": "mm-a", "agent": "claude", "room": "builder"}]
    before = {"mm-a": {}, "mm-b": {}}
    t("removing a hired member on duty is refused", True, "mm-b is on duty — Unhire it first" in froster._removal_refused(before, keep_a))
    write("store/intent/mm-b", "off-duty 2026-11-27T10:00:00Z op\n")
    t("...an off-duty one is removed", "", froster._removal_refused(before, keep_a))
    os.remove(os.path.join(CONF, "store/intent/mm-b"))
    os.remove(os.path.join(CONF, "store/staged/mm-b.bench"))
    t("...one never hired is removed", "", froster._removal_refused(before, keep_a))

    # --- the health window ----------------------------------------------------------
    now = 1_800_000_000
    store.record_statuses({"mm-a": "idle", "mm-b": "asleep"}, now - 7200)
    store.record_statuses({"mm-a": "idle", "mm-b": "asleep"}, now - 7100)
    store.record_statuses({"mm-a": "working"}, now - 3600)
    store.record_statuses({"mm-a": "idle"}, now - 600)
    c = store.connect()
    rows = c.execute("SELECT COUNT(*) AS n FROM status_log WHERE box = 'mm-a'").fetchone()["n"]
    c.close()
    t("one row per change, not per poll", 3, rows)
    h = store.health("mm-a", now)
    t("the totals cover only what was recorded", ({"idle": 3600 + 600, "working": 3000}, 7200),
      (h["totals"], h["covered_s"]))
    t("the segments are the spans in order", [[86400 - 7200, 86400 - 3600, "idle"], [86400 - 3600, 86400 - 600, "working"], [86400 - 600, 86400, "idle"]],
      h["segments"])
    old = store.health("mm-a", now + 86400 * 2)
    t("a status older than the window runs from the window's start", ({"idle": 86400}, 86400), (old["totals"], old["covered_s"]))
    t("a box with no rows is an empty window", (0, []), (store.health("nobody", now)["covered_s"], store.health("nobody", now)["segments"]))
    # Round 4: the floor's own wakes never resume a crontab the orders hold.
    # wake-silent reaches a stopped paused member through wake_start and a
    # running one through wake_resume; under task_hold neither sends RESUME_SH
    # (read by its un-comment: the floor sends the block without its markers).
    from floor import actions  # noqa: E402
    sent = []

    def fake_run(argv, _timeout, _stdin_data=None, env=None):
        sent.append(" ".join(str(a) for a in argv))
        return 0, "floor-ready", ""

    class WakeFleet:
        def get(self):
            return {"units": [{"box": b, "state": "offline", "paused": True, "disarmed": True}
                              for b in ("mm-a", "mm-b")]}

        def request_refresh(self):
            pass

    real_hold, real_run, real_states, real_log = intent.task_hold, actions.run, actions.box_states, actions.log
    actions.run, actions.log = fake_run, (lambda _m: None)
    actions.box_states = lambda: {"mm-a": "stopped", "mm-b": "running"}
    try:
        intent.task_hold = lambda b: "the park of o/r#9 is under way"
        status, payload = actions.do_command(WakeFleet(), {"action": "wake-silent"})
        t("wake-silent under task_hold: both reached", ["mm-a", "mm-b"], [r["box"] for r in payload["results"]])
        t("wake_start starts it", True, any("start mm-a" in c for c in sent))
        t("wake_start and wake_resume send no RESUME_SH", 0, sum("s|^#CREW-FLOOR-PAUSED ||" in c for c in sent))
        t("...and each row says why", [True, True], ["the park of o/r#9" in r["out"] for r in payload["results"]])
        del sent[:]
        intent.task_hold = lambda b: ""
        actions.do_command(WakeFleet(), {"action": "wake-silent"})
        t("unheld, both are resumed (the guard is the hold alone)", 2, sum("s|^#CREW-FLOOR-PAUSED ||" in c for c in sent))
    finally:
        intent.task_hold, actions.run, actions.box_states, actions.log = real_hold, real_run, real_states, real_log
    # Round 6: the floor's own `box start` (a wake that is not a resume, a
    # restart of a stopped box) of a member the host holds task orders for
    # pauses its crontab and marks it unstaged — the tick stages, then arms.
    class StartFleet(WakeFleet):
        def get(self):
            return {"units": [{"box": "mm-b", "state": "offline", "paused": False, "disarmed": False}]}

        def box_unreachable(self, _box):
            return False

    pause_mark = "#CREW-FLOOR-PAUSED \\1"
    hold_file = os.path.join(CONF, "store", "hold", "mm-b")
    unstaged_file = os.path.join(CONF, "store", "tasks", "mm-b.unstaged")
    real_roster = actions.read_roster
    actions.run, actions.log = fake_run, (lambda _m: None)
    actions.box_states = lambda: {"mm-b": "stopped"}
    # Its own roster: the suite points CREW_FLOOR_ROSTER at a fixture without mm-b.
    actions.read_roster = lambda: [{"box": "mm-b", "agent": "claude", "room": "reviewer"}]
    try:
        del sent[:]
        actions.do_command(StartFleet(), {"action": "wake-silent"})
        t("a start with no orders pauses nothing", 0, sum(pause_mark in c for c in sent))
        os.makedirs(os.path.dirname(hold_file), exist_ok=True)
        with open(hold_file, "w") as f:
            f.write("no-new-claims x op\n")
        del sent[:]
        status, payload = actions.do_command(StartFleet(), {"action": "wake-silent"})
        t("a wake's start of a held member pauses its crontab", 1, sum(pause_mark in c for c in sent))
        t("...after the start", True, [i for i, c in enumerate(sent) if "start mm-b" in c][0] < [i for i, c in enumerate(sent) if pause_mark in c][0])
        t("...marks it unstaged for the tick", True, os.path.exists(unstaged_file))
        t("...and says so", True, "paused until the host tick stages its task orders" in payload["results"][0]["out"])
        os.remove(unstaged_file)
        del sent[:]
        status, payload = actions.do_command(StartFleet(), {"action": "restart", "box": "mm-b", "mode": "graceful"})
        t("a restart of a stopped held member pauses it too", (200, 1, True),
          (status, sum(pause_mark in c for c in sent), os.path.exists(unstaged_file)))
    finally:
        actions.run, actions.box_states, actions.log, actions.read_roster = real_run, real_states, real_log, real_roster
        for path in (hold_file, unstaged_file):
            if os.path.exists(path):
                os.remove(path)
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print("member: passed %d, failed %d" % (passed, len(failures)))
sys.exit(1 if failures else 0)
