"""A member's intent, as the floor reads it (#898).

What the operator wants of a member — stopped, paused, off duty, or (no
file) on duty — is one file per member, `<config>/store/intent/<box>`,
written by the CLI (shared/lib/host/intent.sh) and obeyed by the host tick.
The floor only READS it here: every write goes through the CLI's own verbs
(floor/member.py), so there is one implementation of what a stop, a pause or
an unhire does, and the console and `crew status` read one fact.

The pre-#898 pause marker, `<config>/store/paused/<box>`, held a member off
exactly as `stopped` does now and reads as `stopped`.

`note()` is word for word the CLI's `intent_note`: the two consoles
describing one member differently is the defect, not the wording.
"""

import os

INTENTS = ("stopped", "paused", "off-duty")
SERVICES = ("gh", "agent", "tg")


def _config_dir():
    from floor.roster import CONFIG_DIR
    return CONFIG_DIR


def read(box, config_dir=None):
    """{"intent", "since", "actor", "stopping", "logout"} for BOX. `intent` is
    "on-duty" when no file stands; an unreadable or unknown word reads as
    "stopped" — a file someone wrote means "hold it", the answer that spends
    nothing."""
    d = config_dir or _config_dir()
    rec = {"intent": "on-duty", "since": "", "actor": "", "stopping": False, "logout": False}
    path = os.path.join(d, "store", "intent", box)
    try:
        with open(path, encoding="utf-8") as f:
            words = (f.readline() or "").split()
    except FileNotFoundError:
        if os.path.exists(os.path.join(d, "store", "paused", box)):
            rec["intent"] = "stopped"
        return rec
    except OSError:
        words = []
    rec["intent"] = words[0] if words and words[0] in INTENTS else "stopped"
    rec["since"] = words[1] if len(words) > 1 else ""
    rec["actor"] = words[2] if len(words) > 2 else ""
    rec["stopping"] = "stopping" in words[3:]
    rec["logout"] = "logout" in words[3:]
    rec["restage_failed"] = ""
    rec["restage"] = ""
    rec["restage_fails"] = 0
    try:
        with open(os.path.join(d, "store", "restage-owed", box), encoding="utf-8") as f:
            lines = f.read().split("\n") + ["", "", ""]
        rec["restage"] = lines[0].strip()
        rec["restage_failed"] = lines[1].strip()
        rec["restage_fails"] = int(lines[2]) if lines[2].strip().isdigit() else 0
    except OSError:
        pass
    return rec


def restage_note(rec):
    """Its re-stage with its fleet's repository (#1014) in one phrase, word
    for word the CLI's `restage_note` (shared/lib/host/intent.sh), or ""."""
    st, why, n = rec.get("restage", ""), rec.get("restage_failed", ""), rec.get("restage_fails", 0)
    if st == "failed":
        return "re-stage failed — %s" % why
    if st == "owed":
        if n > 0:
            return "re-stage owed — failed %d time(s) in a row: %s" % (n, why)
        return "re-stage owed — made at its next start"
    return ""


def held(box, config_dir=None):
    """Whether the operator holds BOX off (any intent but on duty)."""
    return read(box, config_dir)["intent"] != "on-duty"


def note(rec):
    """The hold in one sentence, or "" when on duty; a re-stage it owes is
    added (#1028 r8 C), whatever the hold — the CLI's `intent_note`."""
    base = _note_base(rec)
    if not base:
        return ""
    rn = restage_note(rec)
    if not rn or base.startswith("held by the host: not re-staged"):
        return base
    return "%s · %s" % (base, rn)


def _note_base(rec):
    w = rec["intent"]
    if w == "stopped" and rec["actor"] == "host(#1014)":
        # The host's hold (#1014), and a re-stage that failed, with its reason.
        why = rec.get("restage_failed", "")
        if why:
            return "held by the host: not re-staged with its fleet's repository — %s" % why
        if rec["stopping"]:
            return "stopping, held by the host until its fleet's repository is settled (#1014)"
        return "held by the host until its fleet's repository is settled (#1014)"
    if w == "stopped":
        if rec["stopping"]:
            return "stopping by operator — finishing its run, then stopped"
        return "stopped by operator — Start lifts it"
    if w == "paused":
        return "paused by operator%s — Resume continues it" % (
            " since %s" % rec["since"] if rec["since"] else "")
    if w == "off-duty":
        if rec["stopping"]:
            return "going off duty — finishing its run, then its claims go back"
        return "off duty — Hire puts it back"
    return ""


def logged_out(box, config_dir=None):
    """The services whose login the operator removed from BOX, in SERVICES
    order — `<config>/store/logout/<box>.<svc>` (shared/lib/host/intent.sh)."""
    d = os.path.join(config_dir or _config_dir(), "store", "logout")
    return [s for s in SERVICES if os.path.exists(os.path.join(d, "%s.%s" % (box, s)))]


def unstaged(box, config_dir=None):
    """The repositories BOX's box was staged without, as the host tick last
    said (`<config>/store/unstaged/<box>`), or ""."""
    path = os.path.join(config_dir or _config_dir(), "store", "unstaged", box)
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def _setting(key, config_dir):
    """KEY as the CLI's tick_conf_value reads it: the last assignment wins,
    fleet.conf after fleet.defaults.conf, an `export ` prefix and quotes
    allowed — one reading of one setting on both sides."""
    from floor.roster import CREW_ROOT
    val = ""
    for path in (os.path.join(CREW_ROOT, "shared", "conf", "fleet.defaults.conf"),
                 os.path.join(config_dir, "fleet.conf")):
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    t = line.strip()
                    if t.startswith("export "):
                        t = t[len("export "):].lstrip()
                    if t.startswith(key + "="):
                        val = t.split("=", 1)[1].strip().replace('"', "").replace("'", "")
        except OSError:
            pass
    return val


def order_max_fails(config_dir=None):
    """TASK_ORDER_MAX_FAILS (fleet.defaults.conf, the fleet's fleet.conf over
    it): the failures after which an order is the operator's (Needs you)."""
    v = _setting("TASK_ORDER_MAX_FAILS", config_dir or _config_dir())
    return int(v) if v.isdigit() and int(v) > 0 else 3


def task_hold(box, config_dir=None):
    """Why the host keeps BOX's crontab paused for its task orders (#1013), or
    "": an order under way that has not failed TASK_ORDER_MAX_FAILS times, or
    orders it could not stage. Such a pause is the host tick's to lift, not a
    Resume's — the floor never offers or sends one for it."""
    d = config_dir or _config_dir()
    tdir = os.path.join(d, "store", "tasks")
    if os.path.exists(os.path.join(tdir, box + ".unstaged")):
        return "its task orders could not be staged — held until they are; the host tick retries"
    t = tasks(box, d)
    if t["order"] and t["fails"] < order_max_fails(d):
        verb, ref = t["order"].split(" ", 1)
        return "the %s of %s is under way — the host tick finishes it, then resumes it" % (verb, ref)
    return ""


def task_records(box, config_dir=None):
    """True when the host holds task orders BOX's box must read before its
    crontab is live (#1013 r6) — the CLI's task_has_orders, or orders it
    could not stage. A box started with any is staged first; the floor, which
    starts one with a raw `box start`, pauses it and leaves that to the tick."""
    d = config_dir or _config_dir()
    tdir = os.path.join(d, "store", "tasks")
    if os.path.exists(os.path.join(d, "store", "hold", box)) or os.path.exists(os.path.join(tdir, box + ".unstaged")):
        return True
    for kind in ("parked", "next", "order", "cancelled", "unboard"):
        try:
            if os.path.getsize(os.path.join(tdir, "%s.%s" % (box, kind))) > 0:
                return True
        except OSError:
            pass
    return False


def mark_unstaged(box, config_dir=None):
    """BOX's box may not hold the host's task orders (#1013 r6): marked as the
    CLI marks it (task_unstaged_mark), so the host tick stages them and makes
    its crontab live (task_cron_arm). A count already there is kept."""
    tdir = os.path.join(config_dir or _config_dir(), "store", "tasks")
    path = os.path.join(tdir, box + ".unstaged")
    if os.path.exists(path):
        return
    try:
        os.makedirs(tdir, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write("0\n")
    except OSError:
        pass


def tasks(box, config_dir=None):
    """The operator's orders on BOX's tasks (#1013), as the CLI keeps them
    (shared/lib/host/tasks.sh): {"hold": the no-new-claims hold stands,
    "parked": [refs], "order": "park o/r#5" under way or "", "fails": n,
    "unstaged": the orders could not be staged (held until they are)}."""
    d = config_dir or _config_dir()
    tdir = os.path.join(d, "store", "tasks")
    rec = {"hold": os.path.exists(os.path.join(d, "store", "hold", box)), "parked": [], "order": "", "fails": 0,
           "unstaged": os.path.exists(os.path.join(tdir, box + ".unstaged"))}
    try:
        with open(os.path.join(tdir, box + ".parked"), encoding="utf-8") as f:
            rec["parked"] = [w[0] for w in (ln.split() for ln in f.read().splitlines()) if w and "#" in w[0]]
    except OSError:
        pass
    try:
        with open(os.path.join(tdir, box + ".order"), encoding="utf-8") as f:
            w = (f.readline() or "").split()
        if len(w) >= 2 and w[0] in ("park", "cancel"):
            rec["order"] = "%s %s" % (w[0], w[1])
    except OSError:
        pass
    try:
        with open(os.path.join(tdir, box + ".fails"), encoding="utf-8") as f:
            rec["fails"] = int((f.readline() or "0").strip() or 0)
    except (OSError, ValueError):
        pass
    return rec


def tasks_note(t):
    """The orders in one line, as `crew status` says them (task_note), or ""."""
    parts = []
    if t.get("hold"):
        parts.append("no new claims — it finishes what it holds; Start lifts it")
    order = t.get("order") or ""
    if order:
        verb, ref = order.split(" ", 1)
        parts.append("%s %s%s" % ("parking" if verb == "park" else "cancelling", ref,
                                  " — %d failed attempt(s)" % t["fails"] if t.get("fails") else ""))
    parked = [r for r in t.get("parked") or [] if not order or r != order.split(" ", 1)[1]]
    if parked:
        parts.append("parked: " + " ".join(parked))
    if t.get("unstaged"):
        parts.append("its task orders are NOT staged — held until they are")
    return " · ".join(parts)


def in_review(box, config_dir=None):
    """The pull request BOX's member sleeps awaiting review of (#1061),
    `repo#num`, as the host tick recorded it at the idle stop
    (`<config>/store/in-review/<box>`), or "". A record whose context reads
    `closed` is a PR merged or closed while the wake waits on admission: no
    longer in review."""
    path = os.path.join(config_dir or _config_dir(), "store", "in-review", box)
    try:
        with open(path, encoding="utf-8") as f:
            fields = f.read().split()
    except OSError:
        return ""
    if not fields or (len(fields) > 3 and fields[3] == "closed"):
        return ""
    return fields[0]


def waiting(box, config_dir=None):
    """The issues assigned to BOX's member that wait on a person (labelled
    LABEL_NEEDS_HUMAN), `repo#num` space-separated, as the host tick last
    read them (`<config>/store/waiting/<box>`), or ""."""
    path = os.path.join(config_dir or _config_dir(), "store", "waiting", box)
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""
