#!/usr/bin/env python3
"""The host's push scheduler (#1024 PR 3a, floor/pushsched.py), offline.

Covered: the apportionment of the per-fleet minimums (one slot always
shared for every fleet, C1; ties by fleet id, C6); the bound fixed at `e`
and admission instead of a drop (P5: refused at once, `busy`, no strike;
each box's own wait); the lanes (a cut moves to long with a new `e` and a
mark; marks only on cuts; non-push roles long only, N1; a large push that
cannot start in time refused truthfully, P2); the grant order (sticky,
guarantee, shared, over); the epoch (ruling (ii): a waking fleet's guarantee
never overtakes an ask that joined before it, by ask order, never by
timestamp, C4); a box down (eligible only, N2); orphaned slots and a short
disk as exceptions, never breaks (C3); the clock moving back; and the
socket (the peer's fleet, never a field; the box on that fleet's roster; one
ask a connection; a cut granted again on the same connection, N7; the
singleton, N6; a restart refuses `host`, N9; the slot's lock living with the
push, N3).

T-share-grid: the architect's simulation (sc3t.py, epoch mode) and the
plan's layouts, driven against the REAL Core with a fake clock: no under ask
waits past the bound fixed at its `e`, at its grant or still waiting at the
end of a run (C7), and no honest push is refused within the cap.
"""

import itertools
import os
import random
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

TMP = tempfile.mkdtemp(prefix="crew-pushsched.")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "server"))
os.environ["CREW_HOST_STATE_DIR"] = TMP
os.environ["CREW_FLEETS_DIR"] = os.path.join(TMP, "no-fleets")
from floor import pushsched  # noqa: E402
from floor.pushsched import Core, Refuse, apportion, HOLD_FAST, HOLD_LONG, MARGIN_S  # noqa: E402

failures = []
passed = 0


def t(name, want, got):
    global passed
    if want == got:
        passed += 1
        print("ok   pushsched: " + name)
    else:
        failures.append(name)
        print("FAIL pushsched: %s: want %r, got %r" % (name, want, got))


def refusal(fn, *a, **k):
    try:
        fn(*a, **k)
    except Refuse as e:
        return e.gate, e.reason
    return None


# C2: the bound's constant is the slot's real hold: the run's cap, the slack
# `timeout` has past the floor's own kill, its kill grace, the probe period.
t("hold-fast-is-the-real-hold", (260, 240), (HOLD_FAST, pushsched.RUN_FAST))
t("hold-long-is-the-real-hold", 980, HOLD_LONG)

# --- the apportionment (C1, C6) ------------------------------------------------
t("apportion-fits", {"a": 1, "b": 1, "c": 1}, apportion({"a": 1, "b": 1, "c": 1}, 3))
t("apportion-min0-keeps-a-shared-slot", {"a": 1, "b": 1, "c": 0}, apportion({"a": 2, "b": 1, "c": 0}, 3))
t("apportion-oversubscribed-ties-by-id", {"a": 1, "b": 1, "c": 0, "d": 0}, apportion({"d": 1, "c": 1, "b": 1, "a": 1}, 3))
t("apportion-clamped", {"a": 3}, apportion({"a": 9}, 3))
for mins in ({"a": 2, "b": 1, "c": 0}, {"a": 3, "b": 0}, {"a": 1, "b": 1, "c": 1, "d": 1}, {"a": 2, "b": 2},
             {"a": 3}, {"a": 0, "b": 0}, {"a": 1, "b": 2, "c": 0, "d": 1}):
    g = apportion(mins, 3)
    t("apportion-every-fleet-has-a-shared-slot[%s]" % ",".join("%s%d" % kv for kv in sorted(mins.items())),
      True, all(3 - (sum(g.values()) - g[f]) >= 1 for f in g))


# --- the core ------------------------------------------------------------------
def core(mins=None, fast=3, long=1, **k):
    logs = []
    c = Core(mins or {}, fast=fast, long=long, log=logs.append, **k)
    c.logs = logs
    return c


def grants(c, now):
    return [(a.fleet, a.box, a.slot) for a, kind in c.assign(now) if kind == "grant"]


c = core({"a": 1})
a1 = c.want("a", "b1", 1800, 0)
t("first-ask-on-an-idle-host-bound-0", (0, "U", "F"), (a1.dl, a1.cls, a1.lane))
t("grant-on-assign", [("a", "b1", "F0")], grants(c, 0))
t("duplicate-want-refused", "busy", (refusal(c.want, "a", "b1", 1800, 1) or ("",))[0])

# P5: admission refuses at once, `busy`, what cannot start within the box's
# own wait; no strike; nothing left queued. Each box's own wait decides.
c = core({"a": 0})
for i in range(3):
    c.want("a", "r%d" % i, 1800, 0)
grants(c, 0)
for i in range(15):
    c.want("a", "q%d" % i, 7200, 1)
k_ok = (1800 - HOLD_FAST - MARGIN_S) // HOLD_FAST
r = refusal(c.want, "a", "late", 1800, 2)
t("admission-busy-at-once", ("busy", True), (r[0] if r else None, "nothing was pushed" in (r or ("", ""))[1]))
t("admission-left-nothing-queued", False, ("a", "late") in c.elig)
t("admission-no-strike", 0, c.strikes_of(("a", "late"), 2))
t("admission-logged", True, any("admission refused" in x for x in c.logs))
t("admission-own-wait", 6 * HOLD_FAST, c.want("a", "patient", 7200, 3).dl)
t("admission-bound-of-k", True, k_ok >= 4)

# The bound, by hand: one fleet, FAST 3, K ahead.
c = core({"a": 1})
for i in range(3):
    c.want("a", "r%d" % i, 1800, 0)
grants(c, 0)
x = c.want("a", "x", 7200, 1)
t("bound-k3-m3", HOLD_FAST, x.dl)
y = c.want("a", "y", 7200, 2)
t("bound-k4-m3-fleet-g1", HOLD_FAST, y.dl)
# B_fleet: K_f = 4 with g' = 1 is 4 holds; B_host: 4 // 3 = 1 hold.
t("bound-min-of-the-two", min(4 // 3, 4) * HOLD_FAST, y.dl)

# N1: a role that is not a push role starts long, always.
c = core({"a": 1})
t("nonpush-role-long-only", "L", c.want("a", "rev", 1800, 0, push_role=False).lane)

# The fast lane's cut moves the ask to long with a NEW e, marks the box, no
# strike; the box's next ask starts long; a run that landed marks nothing.
c = core({"a": 1})
a = c.want("a", "b1", 1800, 0)
grants(c, 0)
moved = c.done(a, 150, cut=True)
t("cut-moves-long-new-e", ("L", 150, "eligible"), (moved.lane, moved.e, moved.state))
t("cut-marks-the-box", True, c.marks[("a", "b1")] > 150)
t("cut-no-strike", 0, c.strikes_of(("a", "b1"), 150))
t("cut-wait-counts-what-passed", 1800, moved.wait_s)
grants(c, 150)
t("moved-granted-long", "L0", moved.slot)
c.done(moved, 400)
t("marked-box-next-ask-long", "L", c.want("a", "b1", 1800, 500).lane)
c = core({"a": 1})
a = c.want("a", "b2", 1800, 0)
grants(c, 0)
c.done(a, 239)
t("landed-run-marks-nothing", ("F", False), (c.want("a", "b2", 1800, 300).lane, ("a", "b2") in c.marks))
c = core({"a": 1})
a = c.want("a", "b3", 1800, 0)
grants(c, 0)
c.done(a, 100, penalize=True)
t("penalty-is-a-strike", 1, c.strikes_of(("a", "b3"), 101))
t("strike-ages-out", 0, c.strikes_of(("a", "b3"), 101 + pushsched.STRIKE_WINDOW_S))

# P2: a large push that cannot start in time is refused truthfully.
c = core({"a": 1})
for i in range(2):
    m = c.want("a", "big%d" % i, 7200, 0, push_role=False)
grants(c, 0)
r = refusal(c.want, "a", "big2", 1800, 1, push_role=False)
t("long-admission-refused-split-it", ("busy", True), (r[0] if r else None, "split it" in (r or ("", ""))[1]))
# A cut whose move cannot start in its wait is refused the same way.
c = core({"a": 1})
L = c.want("a", "lhog", 7200, 0, push_role=False)
L2 = c.want("a", "lhog2", 7200, 0, push_role=False)
f = c.want("a", "f", 1800, 0)
grants(c, 0)
t("cut-move-refused-when-it-cannot-start", "busy", (refusal(c.done, f, 150, cut=True) or ("",))[0])

# Over asks: no bound; refused `share` once they could not finish in time.
c = core({"a": 1}, cap=12)
hog = ("a", "hog")
c.runs[hog] = [[0, 1800]]
o = c.want("a", "hog", 1800, 1800)
t("over-has-no-bound", ("O", None), (o.cls, o.dl))
for i in range(3):
    c.want("a", "u%d" % i, 1800, 1800)
grants(c, 1800)
t("over-waits-behind-under", True, ("a", "hog") in c.elig)
ref = [(a.box, a.gate) for a, kind in c.assign(3600) if kind == "refuse"]
t("over-refused-share-past-its-time", [("hog", "share")], ref)

# N2: a box down cancels its eligible ask only; a granted run is closed,
# charged, no strike, and its slot freed.
c = core({"a": 1})
g = c.want("a", "run", 1800, 0)
grants(c, 0)
w = c.want("a", "wait", 1800, 0)
c.abandon(w, 10)
t("box-down-eligible-removed", False, ("a", "wait") in c.elig)
c.abandon(g, 20)
t("box-down-granted-closed-charged", (None, 20.0, 0), (c.slots["F0"], c.used(("a", "run"), 20), c.strikes_of(
    ("a", "run"), 20)))

# The order: sticky, then guarantee, then shared, then over.
c = core({"a": 1, "b": 1, "z": 1})
ra = [c.want("a", "a%d" % i, 7200, 0) for i in range(3)]
grants(c, 0)
older_a = c.want("a", "a9", 7200, 1)
bw = c.want("b", "b0", 7200, 2)
c.done(ra[0], 100)
t("guarantee-waits-for-older-asks-epoch", [("a", "a9", "F0")], grants(c, 100))
c.done(ra[1], 110)
t("guarantee-then-granted", [("b", "b0", "F1")], grants(c, 110))
c = core({"a": 1, "b": 1, "c": 1})
ra = [c.want("a", "a%d" % i, 7200, 0) for i in range(2)]
rc = c.want("c", "c0", 7200, 0)
grants(c, 0)
nb = c.want("b", "b5", 7200, 5)
nc = c.want("c", "c6", 7200, 6)
c.done(rc, 50)
t("sticky-before-an-older-guarantee", [("c", "c6", "F2")], grants(c, 50))
c.done(ra[0], 60)
t("then-the-guarantee", [("b", "b5", "F0")], grants(c, 60))

# The guarantee step, by itself: a fleet below its g' takes the slot ahead of
# an older ask of a fleet at its g' that joined AFTER this fleet began
# asking (shared would take the older one).
c = core({"a": 1, "b": 2})
ra = [c.want("a", "a%d" % i, 7200, 0) for i in range(3)]
grants(c, 0)
b0 = c.want("b", "b0", 7200, 2)
a10 = c.want("a", "a10", 7200, 3)
c.done(ra[0], 10)
t("guarantee-first-grant", [("b", "b0", "F0")], grants(c, 10))
b1 = c.want("b", "b1", 7200, 11)
c.done(ra[1], 20)
t("guarantee-ahead-of-an-older-shared-ask", [("b", "b1", "F1")], grants(c, 20))

# C4: activation is the ask ORDER: two fleets asking at the same instant.
c = core({"a": 1, "b": 1, "z": 1})
rz = [c.want("z", "z%d" % i, 7200, 0) for i in range(3)]
grants(c, 0)
a1 = c.want("a", "a1", 7200, 10)
b1 = c.want("b", "b1", 7200, 10)
t("tie-activation-by-seq", (True, False), (c.alpha["b"] > a1.key, c.alpha["a"] > b1.key))
t("tie-later-fleet-blocked", (False, True), (c.guarantee("a")[2], c.guarantee("b")[2]))
t("tie-p-term-in-the-bound", (HOLD_FAST, (a1.e + a1.dl - b1.e) + HOLD_FAST), (a1.dl, b1.dl))
c.done(rz[0], 100)
t("tie-first-asker-first", [("a", "a1", "F0")], grants(c, 100))

# Ruling (ii): a quiet fleet's guarantee does not count; it starts when it asks.
c = core({"busy": 1, "q1": 1, "q2": 1})
for i in range(3):
    c.want("busy", "h%d" % i, 1800, 0)
grants(c, 0)
x = c.want("busy", "x", 1800, 1)
t("quiet-fleets-not-counted", (0, HOLD_FAST), (c.guarantee("busy")[0], x.dl))
c.want("q1", "w", 1800, 2)
t("asking-fleet-counted", 1, c.guarantee("busy")[0])

# C3: an orphaned slot and a disk short of a push are exceptions, logged as
# such, never a break; an orphan is free again once its lock is let go.
held = {"F0": True}
c = core({"a": 1}, fast=1, probe=lambda s: not held.get(s))
c.orphans.add("F0")
a = c.want("a", "o", 1800, 0)
t("orphan-not-granted", [], grants(c, 0))
held["F0"] = False
c.reprobe(HOLD_FAST + 50)
t("orphan-free-after-probe", [("a", "o", "F0")], grants(c, HOLD_FAST + 50))
t("orphan-wait-is-an-exception", (0, 1), (c.breaks, c.exceptions))
seen = []
c = core({"a": 1}, disk_ok=lambda n: seen.append(n) or False)
c.want("a", "d", 1800, 0)
t("disk-short-not-granted", [], grants(c, 0))
t("disk-counts-only-what-runs", 0, seen[0])
c = core({"a": 1}, fast=2, disk_ok=lambda n: seen.append(n) or True)
c.orphans.add("F1")
seen[:] = []
c.want("a", "d", 1800, 0)
grants(c, 0)
t("disk-counts-an-orphaned-slot", [1], seen)
c = core({"a": 1, "idle1": 3, "idle2": 3}, disk_ok=lambda n: seen.append(n) or True)
seen[:] = []
c.want("a", "d", 1800, 0)
grants(c, 0)
c.want("a", "e", 1800, 1)
grants(c, 1)
t("disk-no-reservation-idle-fleet", [0, 1], seen)
c = core({"a": 1}, fast=1)
h = c.want("a", "hog", 1800, 0)
grants(c, 0)
late = c.want("a", "late", 1800, 0)
late.dl = 0
c.done(h, 100)
grants(c, 100)
t("bound-broken-logged-and-counted", (1, True), (c.breaks, any("SC3 bound broken" in m for m in c.logs)))

# The clock moving back: use never goes negative, a run closes at its start.
c = core({"a": 1})
a = c.want("a", "b", 1800, 1000)
grants(c, 1000)
c.done(a, 900)
t("clock-back-use-clamped", True, c.used(("a", "b"), 900) >= 0 and c.used(("a", "b"), 1000) >= 0)
t("clock-back-ask-admitted", "eligible", c.want("a", "b", 1800, 500).state)

# A granted floor that found the slot's lock held: the slot is an orphan and
# the ask waits again at its own e.
c = core({"a": 1}, fast=2)
a = c.want("a", "b", 1800, 0)
grants(c, 0)
e0, s0 = a.e, a.slot
c.orphan_return(a, 1)
t("orphan-return-keeps-e", (e0, "eligible", True), (a.e, a.state, s0 in c.orphans))
t("orphan-return-granted-elsewhere", True, grants(c, 1)[0][2] != s0)


# --- T-share-grid: the architect's simulation against the real Core ------------
FAST_S, PUSH_S, RUN_MAX = pushsched.FAST_S, pushsched.PUSH_S, pushsched.RUN_MAX
RUN_FAST = pushsched.RUN_FAST
INF = 10 ** 9


def grid(fleets, strat, need, gap, hours=4, seed=0):
    """fleets: [(min, hostile, background, honest?)]; one run, sc3t.py's model."""
    rng = random.Random(seed)
    boxes, fleet_of = [], {}
    for fi, (_, nh, nb, hon) in enumerate(fleets):
        for i in range(nh):
            b = "h%d.%d" % (fi, i)
            boxes.append(b)
            fleet_of[b] = "f%d" % fi
        for i in range(nb):
            b = "b%d.%d" % (fi, i)
            boxes.append(b)
            fleet_of[b] = "f%d" % fi
        if hon:
            boxes.append("honest")
            fleet_of["honest"] = "f%d" % fi
    c = Core({"f%d" % i: f[0] for i, f in enumerate(fleets)}, fast=3, long=1, cap=12)
    win = c.win
    H = sum(1 for b in boxes if b[0] == "h")
    nxt, hi, plan, mark_until = {}, 0, {}, {}
    for b in boxes:
        if b[0] == "h":
            nxt[b] = (hi * win // max(H, 1)) if strat == "pulse" else 0
            hi += 1
        elif b[0] == "b":
            nxt[b] = rng.randint(0, 1800)
    nxt["honest"] = rng.randint(0, 900)
    asks, running = {}, {}
    st = dict(asks=0, refused=0, wU=0, dlmax=0, landed=0)

    def work_of(b, now):
        if b == "honest":
            return need
        if b[0] == "b":
            return (rng.randint(3, 30), rng.randint(2, 20))
        if strat in ("greedy", "pulse"):
            return (FAST_S + 1, 0) if mark_until.get(b, -1) < now else (RUN_MAX, 0)
        if strat in ("justunder", "fburst"):
            return (FAST_S - 1, PUSH_S)
        if strat == "short":
            return (59, 0)
        return rng.choice([(5, 5), (59, 0), (FAST_S - 1, PUSH_S), (FAST_S + 1, 0), (600, 0), (RUN_MAX, 0)])

    def after(b, now):
        if b == "honest":
            nxt[b] = now + gap
        elif b[0] == "b":
            nxt[b] = now + rng.randint(300, 1800)
        else:
            nxt[b] = now + (win if strat == "pulse" else 0)
            if strat == "fburst":
                nxt[b] = (now // 1800 + 1) * 1800

    now, end = 0, hours * 3600
    while now < end:
        for b, (stop, cut) in sorted(running.items(), key=lambda kv: kv[1][0]):
            if stop > now:
                continue
            del running[b]
            a = asks.pop(b)
            try:
                moved = c.done(a, now, cut=cut)
            except Refuse:
                moved = None
                st["refused"] += b == "honest"
                nxt[b] = now + 300
            if cut:
                mark_until[b] = now + pushsched.MARK_S
            if moved is not None:
                asks[b] = moved
                continue
            if not cut:
                st["landed"] += b == "honest"
                after(b, now)
        for b in boxes:
            if b not in asks and nxt.get(b, INF) <= now:
                nxt[b] = INF
                try:
                    a = c.want(fleet_of[b], b, 1800, now)
                except Refuse:
                    st["refused"] += b == "honest"
                    nxt[b] = now + 300
                    continue
                asks[b] = a
                if a.lane == "F" or b not in plan:
                    plan[b] = work_of(b, now)
                if b == "honest":
                    st["asks"] += 1
                    if a.lane == "F" and a.cls == "U":
                        st["dlmax"] = max(st["dlmax"], a.dl)
        for a, kind in c.assign(now):
            b = a.box
            if kind == "refuse":
                asks.pop(b, None)
                st["refused"] += b == "honest"
                nxt[b] = now + 300
                continue
            pre, push = plan[b]
            if b == "honest" and a.cls == "U" and a.lane == "F":
                st["wU"] = max(st["wU"], now - a.e)
            if a.lane == "F":
                if pre > FAST_S:
                    running[b] = (now + FAST_S, True)
                else:
                    running[b] = (now + max(1, min(pre + min(push, PUSH_S), RUN_FAST)), False)
            else:
                running[b] = (now + max(1, min(pre + push, RUN_MAX)), False)
        cand = [v[0] for v in running.values()] + [v for v in nxt.values() if v > now]
        now = max(now + 1, min(cand)) if cand else end
    st["breaks"] = c.breaks
    st["leftover"] = len(c.overdue(end))
    return st


SCEN = [
    # sc3t.py's grid (the architect's round 3), with ruling (ii)
    ("A12 honest inside busy fleet 1+8 | quiet fleet 3", [(1, 8, 0, True), (1, 0, 3, False)]),
    ("A12 3 fleets 4h | 4h | 1+3", [(1, 4, 0, False), (1, 4, 0, False), (1, 0, 3, True)]),
    ("A6 defaults 2h | 2h | 1+1h", [(1, 2, 0, False), (1, 2, 0, False), (1, 1, 0, True)]),
    ("A12 one busy fleet 1+11, two idle fleets", [(1, 11, 0, True), (1, 0, 0, False), (1, 0, 0, False)]),
    ("X1 honest alone in a fleet | 4h | 4h", [(1, 4, 0, False), (1, 4, 0, False), (1, 0, 0, True)]),
    ("Z min-0 fleet beside mins 2+1", [(2, 4, 0, False), (1, 4, 0, False), (0, 0, 3, True)]),
]
SCEN_PLAN = [
    # the plan's §A.3 layouts and the architect's X2-X4
    ("A12 hostile fleet 8 | honest fleet 1+3", [(1, 8, 0, False), (1, 0, 3, True)]),
    ("A12 3 fleets honest inside 1+3h | 4h | 4h", [(1, 3, 0, True), (1, 4, 0, False), (1, 4, 0, False)]),
    ("A12 fleet min 2 (8h) | honest fleet min 1", [(2, 8, 0, False), (1, 0, 3, True)]),
    ("A12 no guarantees, honest + 11 hostile", [(0, 11, 0, True)]),
    ("A12 4 fleets, sum min 4, honest apportioned 0", [(1, 3, 0, False), (1, 3, 0, False), (1, 2, 0, False),
                                                       (1, 0, 2, True)]),
    ("X2 honest alone | 11 hostile", [(1, 11, 0, False), (1, 0, 0, True)]),
    ("X3 honest inside 1+5 | 6h | 2 idle", [(1, 5, 0, True), (1, 6, 0, False), (1, 0, 0, False), (1, 0, 0, False)]),
    ("X4 honest+3bg min 2 | 8h min 1", [(2, 0, 3, True), (1, 8, 0, False)]),
]
# Past the share of a guarantee that is apportioned away, refusals are the
# stated cost (plan §A.2.3); these layouts report theirs, and must not break.
REFUSALS_STATED = ("Z min-0", "4 fleets, sum min 4")
NEEDS = (((5, 5), 600), ((30, 10), 600), ((5, 5), 2400))
rows, total_breaks, total_left = [], 0, 0
quick = os.environ.get("PUSHSCHED_QUICK") == "1"
for name, fleets, strats, seeds, needs in (
        [(n, f, ("justunder", "rand", "fburst"), (0, 1), NEEDS) for n, f in SCEN]
        + [(n, f, ("greedy", "justunder", "short", "fburst"), (0,), NEEDS[:2]) for n, f in SCEN_PLAN]):
    if quick:
        strats, seeds, needs = strats[:1], seeds[:1], needs[:1]
    wu = dl = ref = brk = left = 0
    for strat, (need, gap), seed in itertools.product(strats, needs, seeds):
        s = grid(fleets, strat, need, gap, seed=seed)
        wu, dl = max(wu, s["wU"]), max(dl, s["dlmax"])
        ref += s["refused"]
        brk += s["breaks"]
        left += s["leftover"]
    total_breaks += brk
    total_left += left
    rows.append((name, wu, dl, ref, brk, left))
    print("grid | %-48s | worst under wait %5d | worst dl %5d | honest refused %3d | breaks %d | left %d" % (
        name, wu, dl, ref, brk, left))
    t("share-grid-no-break[%s]" % name, (0, 0), (brk, left))
    if not any(k in name for k in REFUSALS_STATED):
        t("share-grid-no-honest-refused[%s]" % name, 0, ref)


# --- the socket ----------------------------------------------------------------
def roster(d, lines):
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "fleet.roster"), "w") as f:
        f.write(lines)


FA = os.path.join(TMP, "fa")
roster(FA, "b1 claude builder\nb2 claude builder\nr1 claude reviewer\n")
ME = os.getpid()
peer_ok = {"on": True}
S = pushsched.Scheduler(lambda pid: ("fa", FA) if pid == ME and peer_ok["on"] else None, state=TMP,
                        mins={"fa": 1}, fast=1, long=1, log=lambda m: None)
t("sched-starts", True, S.start())
S2 = pushsched.Scheduler(lambda pid: None, state=TMP, mins={}, fast=1, long=1, log=lambda m: None)
t("sched-singleton", False, S2.start())


def ask(box, wait=1800):
    cl = pushsched.Client(path=pushsched.sock_path(TMP))
    cl.want(box, wait)
    return cl


def gate_of(fn):
    try:
        fn()
    except Refuse as e:
        return e.gate
    return "none"


peer_ok["on"] = False
cl = ask("b1")
t("sched-unknown-peer-refused", "host", gate_of(lambda: cl.grant(5)))
cl.close()
peer_ok["on"] = True
cl = ask("nobody")
t("sched-box-not-on-the-roster-refused", "host", gate_of(lambda: cl.grant(5)))
cl.close()
cl = ask("b1")
g = cl.grant(5)
t("sched-grant", ("F", "F0", pushsched.RUN_FAST, pushsched.FAST_S), (g["lane"], g["slot"], g["cap_s"], g["fast_s"]))
dup = ask("b1")
t("sched-duplicate-want-refused", "busy", gate_of(lambda: dup.grant(5)))
dup.close()
fd = pushsched.take_slot(g["slot_path"])
t("sched-slot-taken", True, fd is not None)
# N7: the cut is said on the same connection; the second grant follows there.
os.close(fd)
cl.done(cut=True)
g2 = cl.grant(5)
t("sched-cut-granted-long-same-connection", ("L", "L0"), (g2["lane"], g2["slot"]))
# N3: the slot lives with the push: a run that keeps the lock past the floor
# keeps the slot busy; it is not granted again until the lock is let go.
fd = pushsched.take_slot(g2["slot_path"])
child = subprocess.Popen(["sleep", "30"], pass_fds=(fd,))
os.close(fd)
cl.done()
# The last `done` returns once the lease is closed: the box's next push,
# sent the moment it hears this one's answer, is never its duplicate.
with S.cv:
    t("sched-done-closes-the-lease-first", (None, False), (S.core.slots["L0"], ("fa", "b1") in S.core.elig))
cl.close()
time.sleep(0.5)
with S.cv:
    t("sched-slot-held-by-the-run-is-orphan", True, "L0" in S.core.orphans)
r1 = ask("r1")
t("sched-orphan-not-granted", "host", gate_of(lambda: r1.grant(3)))
child.kill()
child.wait()
deadline = time.time() + 15
got = None
while got is None and time.time() < deadline:
    try:
        got = r1.grant(2)
    except Refuse:
        pass
t("sched-slot-free-once-let-go", "L0", (got or {}).get("slot"))
r1.done()
r1.close()
# N9: a restart refuses a waiting ask `host`; nothing was pushed.
# b1 is marked (its cut above): it holds the long slot, b2 the fast one.
hold = ask("b1")
hold.grant(5)
hold2 = ask("b2")
hold2.grant(5)
waiting = ask("r1", 7200)
time.sleep(0.3)
S.stop()
t0 = time.monotonic()
t("sched-restart-refuses-host", "host", gate_of(lambda: waiting.grant(10)))
# At once (within the wait's 1 s tick), not when the floor gives up.
t("sched-restart-refuses-at-once", True, time.monotonic() - t0 < 5)
for c_ in (hold, hold2, waiting):
    c_.close()
t("sched-no-socket-refuses-host", "host", gate_of(lambda: pushsched.Client(
    path=os.path.join(TMP, "none.sock")).want("b1", 1800)))

# The host's config, read where policy.sh writes it; bad values are defaults.
HC = os.path.join(TMP, "host.conf")
with open(HC, "w") as f:
    f.write('HOST_PUSH_FAST="5"\nHOST_PUSH_LONG=99\n')
t("host-slots-read", (5, pushsched.LONG_DEFAULT), pushsched.host_slots(HC))
FB = os.path.join(TMP, "fb")
roster(FB, "t1 claude triage\n")
with open(os.path.join(FB, "fleet.conf"), "w") as f:
    f.write("HOST_MIRROR=1\nFLEET_PUSH_FAST_MIN=2\n")
FC = os.path.join(TMP, "fc")
roster(FC, "r1 claude reviewer\n")
with open(os.path.join(FC, "fleet.conf"), "w") as f:
    f.write("HOST_MIRROR=1\n")
FD = os.path.join(TMP, "fd")
roster(FD, "b1 claude builder\n")
with open(os.path.join(FD, "fleet.conf"), "w") as f:
    f.write("HOST_MIRROR=1\nFLEET_PUSH_FAST_MIN=x\n")
t("fleet-mins-switch-and-push-role", {"fb": 2, "fd": 1}, pushsched.fleet_mins(
    [("fa", FA), ("fb", FB), ("fc", FC), ("fd", FD)], 3))

shutil.rmtree(TMP, ignore_errors=True)
print("pushsched: passed %d, failed %d" % (passed, len(failures)))
sys.exit(1 if failures else 0)
