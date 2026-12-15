#!/usr/bin/env python3
"""The host's push scheduler (#1024 PR 3a, floor/pushsched.py), offline.

Covered: the apportionment of the per-fleet minimums (one slot always
shared for every fleet, C1; ties by fleet id, C6; a fleet that first asks
later joins the table, I-3); the bound fixed at `e` and admission instead of
a drop (P5: refused at once, `busy`, no strike; each box's own wait; a wait
too short for one run said as such, I-8; no grant past an ask's last start,
I-6); the lanes (by the size the ask says, from any role, P-A; a cut moves
to long with a new `e`, or is answered `long`, and marks nothing, I-2/I-4;
the long lane FIFO with its own bound, a large push that cannot start in
time refused truthfully, P2, I-1; an over ask never gives up before the run
ahead can end); the grant order (sticky,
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
T-long-grid: forensics' I-1 grid for big pushes (long pushers back to back,
a big push asking with the long wait): it is always granted, within its
bound, and every refusal is true (the long lane's K really past the wait).
T-late-fleet: forensics' I-3 layout (a 4th fleet pushing after the start).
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
from floor.pushsched import Core, Refuse, apportion, HOLD_FAST, HOLD_LONG, MARGIN_S, FAST_BYTES  # noqa: E402

BIG = FAST_BYTES + 1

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

# P-A: the lane is the size the ask says, from any role: up to FAST_BYTES
# fast, past it (or an ask that says `long`) long.
c = core({"a": 1})
t("small-push-starts-fast-any-role", "F", c.want("a", "rev", 1800, 0, size=FAST_BYTES).lane)
t("big-push-starts-long", "L", c.want("a", "big", 3600, 0, size=BIG).lane)
t("long-said-starts-long", "L", c.want("a", "lng", 3600, 0, size=10, long=True).lane)
t("lane-of", ("F", "L", "L"), (pushsched.lane_of(0), pushsched.lane_of(BIG), pushsched.lane_of(0, True)))

# The fast lane's cut moves the ask to long with a NEW e, no strike, and
# marks nothing (I-2): the box's next small ask starts fast again.
c = core({"a": 1})
a = c.want("a", "b1", 1800, 0)
grants(c, 0)
moved = c.done(a, 150, cut=True)
t("cut-moves-long-new-e", ("L", 150, "eligible"), (moved.lane, moved.e, moved.state))
t("cut-no-strike", 0, c.strikes_of(("a", "b1"), 150))
t("cut-wait-counts-what-passed", (1800, 150 + 1800 - 150 - HOLD_LONG - MARGIN_S), (moved.wait_s, moved.last))
grants(c, 150)
t("moved-granted-long", "L0", moved.slot)
c.done(moved, 400)
t("cut-box-next-small-ask-fast", "F", c.want("a", "b1", 1800, 500).lane)
# A bundle bigger than the ask said is the box's doing: moved, and a strike.
c = core({"a": 1})
a = c.want("a", "liar", 1800, 0, size=10)
grants(c, 0)
moved = c.done(a, 20, cut=True, penalize=True)
t("lied-size-moved-and-struck", ("L", 1), (moved.lane, c.strikes_of(("a", "liar"), 20)))
c = core({"a": 1})
a = c.want("a", "b2", 1800, 0)
grants(c, 0)
c.done(a, 239)
t("landed-run-stays-fast", "F", c.want("a", "b2", 1800, 300).lane)
c = core({"a": 1})
a = c.want("a", "b3", 1800, 0)
grants(c, 0)
c.done(a, 100, penalize=True)
t("penalty-is-a-strike", 1, c.strikes_of(("a", "b3"), 101))
t("strike-ages-out", 0, c.strikes_of(("a", "b3"), 101 + pushsched.STRIKE_WINDOW_S))

# P2, I-1: the long lane queues FIFO with its own bound, floor(K_L / LONG)
# x HOLD_LONG; a large push is admitted behind runs and asks while that
# bound and one run fit its wait, and refused at once, truthfully, past it.
c = core({"a": 1})
L0 = c.want("a", "big0", 3600, 0, size=BIG)
grants(c, 0)
L1 = c.want("a", "big1", 3600, 1, size=BIG)
L2 = c.want("a", "big2", 3600, 2, size=BIG)
t("long-fifo-bound", (HOLD_LONG, 2 * HOLD_LONG), (L1.dl, L2.dl))
r = refusal(c.want, "a", "big3", 3600, 3, size=BIG)
t("long-admission-refused-split-it", ("busy", True, True),
  (r[0] if r else None, "split it" in (r or ("", ""))[1], "3 long pushes are ahead" in (r or ("", ""))[1]))
t("long-admission-refusal-is-true", True, 3 * HOLD_LONG + HOLD_LONG + MARGIN_S > 3600)
c.done(L0, 900)
t("long-fifo-first-come", [("a", "big1", "L0")], grants(c, 900))
# An over ask in a full lane is admitted only when it can outlast the run
# ahead of it (I-1: it never gives up before that run can end).
c = core({"a": 1}, cap=12)
c.runs[("a", "hogL")] = [[0, 1800]]
h = c.want("a", "run", 3600, 1800, size=BIG)
grants(c, 1800)
t("over-refused-when-it-cannot-outlast-the-run-ahead", "share",
  (refusal(c.want, "a", "hogL", 2 * HOLD_LONG + MARGIN_S - 1, 1800, size=BIG) or ("",))[0])
o = c.want("a", "hogL", 2 * HOLD_LONG + MARGIN_S, 1801, size=BIG)
t("over-admitted-outlasts-the-run-ahead", ("O", True), (o.cls, o.last - o.e >= HOLD_LONG))
# With a long slot free, nothing is ahead: one run's wait is enough.
c = core({"a": 1}, cap=12)
c.runs[("a", "hogL")] = [[0, 1800]]
c.runs[("a", "other")] = [[0, 900]]
o = c.want("a", "hogL", HOLD_LONG + MARGIN_S, 1800, size=BIG)
t("over-admitted-in-a-free-lane-on-one-run", ("O", [("a", "hogL", "L0")]), (o.cls, grants(c, 1800)))
# A cut whose move cannot start within its wait is answered `long`: the box
# asks again at once as a long push, with its long wait (I-4: never refused
# for the wait it spent in the fast lane).
c = core({"a": 1})
L = c.want("a", "lhog", 7200, 0, size=BIG)
L2 = c.want("a", "lhog2", 7200, 0, size=BIG)
f = c.want("a", "f", 1800, 0)
grants(c, 0)
r = refusal(c.done, f, 150, cut=True)
t("cut-move-answered-long-when-it-cannot-start", ("long", True),
  (r[0] if r else None, "asked again as a long push" in (r or ("", ""))[1]))
t("cut-answered-long-leaves-nothing", (False, None), (("a", "f") in c.elig, c.slots["F0"]))
again = c.want("a", "f", 3600, 151, size=BIG, long=True)
t("cut-asked-again-long-admitted", ("L", 2 * HOLD_LONG), (again.lane, again.dl))
# I-4's case: admitted with a long dl, granted late, cut on an idle long
# lane: moved, not refused.
c = core({"a": 1})
for i in range(3):
    c.want("a", "r%d" % i, 7200, 0)
grants(c, 0)
x = c.want("a", "x", 1800, 1)
for i in range(3):
    c.done(c.slots["F%d" % i], 200)
grants(c, 200)
moved = c.done(x, 350, cut=True)
t("cut-on-an-idle-long-lane-moved", ("L", "eligible"), (moved.lane, moved.state))
# Forensics' exact I-4: granted at 700, cut at 710, its wait short of a long
# run: answered `long` (asked again with the long wait), never `busy`.
c = core({"a": 1})
for i in range(3):
    c.want("a", "r%d" % i, 7200, 0)
grants(c, 0)
x = c.want("a", "x", 1800, 1)
for i in range(3):
    c.done(c.slots["F%d" % i], 700)
grants(c, 700)
t("cut-late-answered-long-not-busy", "long", (refusal(c.done, x, 710, cut=True) or ("",))[0])

# I-8: a wait too short for one run is refused at once, `wait`, saying so.
c = core({"a": 1})
for w, sz, want in ((60, 0, "wait"), (HOLD_FAST + MARGIN_S - 1, 0, "wait"), (HOLD_FAST + MARGIN_S, 0, "F"),
                    (HOLD_LONG + MARGIN_S - 1, BIG, "wait"), (HOLD_LONG + MARGIN_S, BIG, "L")):
    try:
        x = c.want("a", "w%d" % w, w, 0, size=sz)
        got = x.lane
        c.abandon(x, 0)
    except Refuse as e:
        got = e.gate
        why = e.reason
    t("wait-too-short-%d-%s" % (w, "big" if sz else "small"), want, got)
t("wait-too-short-said", True, "needs at least %ds" % (HOLD_LONG + MARGIN_S) in why
  and "HOST_PUSH_LONG_WAIT_S" in why and "ahead" not in why)

# I-6: nothing is granted past an ask's last start: an under ask held past
# it by an idle slot is refused `busy` then, an exception, said truthfully.
held = {"F0": True}
c = core({"a": 1}, fast=1, probe=lambda s: not held.get(s))
c.orphans.add("F0")
a = c.want("a", "o", 1800, 0)
grants(c, 0)
c.reprobe(1800 - HOLD_FAST - MARGIN_S)
t("no-grant-before-last-start-while-orphaned", [], grants(c, 1800 - HOLD_FAST - MARGIN_S))
out = c.assign(1800 - HOLD_FAST - MARGIN_S + 1)
t("refused-at-its-last-start", [("o", "refuse", "busy")], [(x.box, k, x.gate) for x, k in out])
t("refused-at-last-start-is-an-exception", (1, 0, True), (c.exceptions, c.breaks, "a slot sat idle" in a.reason))

# Over asks: no bound; refused `share` once they could not finish in time.
c = core({"a": 1}, cap=12)
hog = ("a", "hog")
c.runs[hog] = [[0, 1800]]
o = c.want("a", "hog", 1800, 1800)
t("over-has-no-bound", ("O", None), (o.cls, o.dl))
t("over-last-start", 1800 + 1800 - HOLD_FAST - MARGIN_S, o.last)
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
c = core({"a": 1}, disk_ok=lambda n, s=(): seen.append(n) or False)
c.want("a", "d", 1800, 0)
t("disk-short-not-granted", [], grants(c, 0))
t("disk-counts-only-what-runs", 0, seen[0])
c = core({"a": 1}, fast=2, disk_ok=lambda n, s=(): seen.append(n) or True)
c.orphans.add("F1")
seen[:] = []
c.want("a", "d", 1800, 0)
grants(c, 0)
t("disk-counts-an-orphaned-slot", [1], seen)
c = core({"a": 1, "idle1": 3, "idle2": 3}, disk_ok=lambda n, s=(): seen.append(n) or True)
seen[:] = []
c.want("a", "d", 1800, 0)
grants(c, 0)
c.want("a", "e", 1800, 1)
grants(c, 1)
t("disk-no-reservation-idle-fleet", [0, 1], seen)
# I-11: the disk check hears each running push's scratch, to charge it only
# what it may still write.
said = []
c = core({"a": 1}, fast=2, disk_ok=lambda n, s=(): said.append(list(s)) or True)
r = c.want("a", "d", 1800, 0)
grants(c, 0)
c.scratch(r, "/state/pushes/f/r1")
c.want("a", "e", 1800, 1)
grants(c, 1)
t("disk-hears-the-running-scratches", [], said[0])
t("disk-hears-the-running-scratches-2", ["/state/pushes/f/r1"], said[-1])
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


# I-3 / C6: a fleet the table did not have at the start joins on its first
# ask, with its own minimum; when the table must shrink, a fleet whose g'
# drops has its waiting asks made exceptions (the table changed), logged.
c = core({"a": 1, "b": 1, "c": 1})
for f in "abc":
    c.want(f, f + "1", 7200, 0)
grants(c, 0)
w = c.want("c", "c2", 7200, 1)
d = c.want("d", "d1", 1800, 2, fleet_min=1)
t("late-fleet-apportioned-on-its-first-ask", {"a": 1, "b": 1, "c": 0, "d": 0}, c.gp)
t("late-fleet-bound-finite", True, d.dl < 1800)
t("late-fleet-lowered-asks-are-exceptions", (True, False), (w.exc, d.exc))
t("late-fleet-said", True, any("fleet d joined" in m and "lowered for c" in m for m in c.logs))
c = core({"a": 1})
e = c.want("e", "e1", 1800, 0, fleet_min=2)
t("late-fleet-fits-keeps-the-others", ({"a": 1, "e": 2}, False), (c.gp, e.exc))
c2 = core({"a": 1})
c2.want("e", "e1", 1800, 0)
t("late-fleet-default-min", 1, c2.mins["e"])
st = c.stats(0)
t("status-lines", ["pushes: fast 0/3 busy, 1 waiting; long 0/1 busy, 0 waiting; longest wait 0s; guarantees a=1 e=2"],
  pushsched.status_lines(st))
c = core({"a": 2, "b": 2, "c": 1})
lines = pushsched.status_lines(c.stats(0))
t("status-says-a-short-guarantee-c6", True, any("fleet b asks for 2 guaranteed fast slot(s) and gets 1" in x
                                                 for x in lines))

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
    nxt, hi, plan, mark_until, long_next = {}, 0, {}, {}, set()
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
            except Refuse as e:
                moved = None
                st["refused"] += b == "honest"
                nxt[b] = now + 300
                if e.gate == "long":
                    # crew-push asks again at once, as a long push
                    long_next.add(b)
                    nxt[b] = now
            if cut:
                mark_until[b] = now + 3600
            if moved is not None:
                asks[b] = moved
                continue
            if not cut:
                st["landed"] += b == "honest"
                after(b, now)
        for b in boxes:
            if b not in asks and nxt.get(b, INF) <= now:
                nxt[b] = INF
                # A box that was cut lately sends its next push big (the
                # greedy strategies); `long` answers are asked again long.
                big = strat in ("greedy", "pulse") and mark_until.get(b, -1) >= now
                lng = b in long_next
                long_next.discard(b)
                try:
                    a = c.want(fleet_of[b], b, 3600 if big or lng else 1800, now, size=BIG if big else 1000,
                               long=lng)
                except Refuse:
                    st["refused"] += b == "honest"
                    nxt[b] = now + 300
                    continue
                asks[b] = a
                if not lng:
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


# --- T-long-grid: forensics' I-1 grid, for big pushes (round 2) -----------------
def long_grid(long_n, npush, dur, gap, seed, hours=6):
    """Long pushers (big, back to back, re-asking GAP s after each run or
    refusal) and one probe: a big push with the long wait (3600) asking every
    60 s until admitted. (refused, refusals true, granted, waited past its
    bound, breaks)."""
    rng = random.Random(seed)
    c = Core({"a": 1}, fast=3, long=long_n, cap=12)
    nxt = {"b%d" % i: i * 7 for i in range(npush)}
    st0 = random.Random(seed + 1000).randint(1800, hours * 3600 - 3 * 3600)
    nxt["probe"] = st0
    asks, running = {}, {}
    out = dict(refused=0, false=0, granted=None, late=0)
    for now in range(hours * 3600):
        for b, end in list(running.items()):
            if end <= now:
                del running[b]
                c.done(asks.pop(b), now)
                if b != "probe":
                    nxt[b] = now + gap
        for b, at in list(nxt.items()):
            if at is None or at > now or b in asks:
                continue
            nxt[b] = None
            try:
                asks[b] = c.want("a", b, 3600, now, size=BIG)
            except Refuse as e:
                if b == "probe":
                    out["refused"] += 1
                    # True only when K_L really puts its bound past its wait.
                    k = len(c.leases("L")) + sum(1 for x in c.elig.values() if x.lane == "L" and x.cls == "U")
                    if not (e.gate == "busy" and (k // long_n) * HOLD_LONG + HOLD_LONG + MARGIN_S > 3600):
                        out["false"] += 1
                nxt[b] = now + (60 if b == "probe" else gap)
        for a, kind in c.assign(now):
            if kind == "refuse":
                asks.pop(a.box, None)
                if a.box == "probe":
                    out["refused"] += 1
                nxt[a.box] = now + (60 if a.box == "probe" else gap)
                continue
            if a.box == "probe":
                out["granted"] = now - st0
                out["late"] += a.cls == "U" and now - a.e > a.dl + pushsched.CLOCK_SLACK_S
                running[a.box] = now + 300
            else:
                running[a.box] = now + dur(rng)
        if out["granted"] is not None:
            break
    out["breaks"] = c.breaks
    return out


quick_long = [(1, 1, "900s", 5), (1, 2, "900s", 5), (1, 2, "300-960s", 30), (2, 2, "900s", 5)]
full_long = [(ln, n, d, g) for ln in (1, 2) for n in (1, 2, 3) for d in ("900s", "300-960s") for g in (5, 30)]
DURS = {"900s": lambda r: 900, "300-960s": lambda r: r.randint(300, 960)}
for ln, n, d, gap in (quick_long if quick else full_long):
    worst, ref, false, never, late, brk = 0, 0, 0, 0, 0, 0
    for seed in range(2 if quick else 4):
        o = long_grid(ln, n, DURS[d], gap, seed)
        ref += o["refused"]
        false += o["false"]
        never += o["granted"] is None
        late += o["late"]
        brk += o["breaks"]
        worst = max(worst, o["granted"] or 0)
    print("long-grid | LONG %d, %d long pushers, runs %s, re-ask %ds | probe refused %d | worst time to its"
          " grant %ds | never %d | late %d | breaks %d" % (ln, n, d, gap, ref, worst, never, late, brk))
    t("long-grid-no-starvation[L%d,%dp,%s,%ds]" % (ln, n, d, gap), (0, 0, 0, 0), (never, late, brk, false))


# --- T-late-fleet: forensics' I-3 layout (C6, ruling (ii)) -------------------------
def late_fleet(seed, hours=4):
    """Fleets a, b and c (min 1 each, FAST 3) push back to back; fleet d,
    not in the table at the start, asks every 60 s from 1800 s. (d's asks,
    refused, granted, breaks, worst bound)."""
    rng = random.Random(seed)
    c = Core({"a": 1, "b": 1, "c": 1}, fast=3, long=1, cap=12)
    nxt = {f + "1": random.Random(seed * 31 + ord(f)).randint(0, 60) for f in "abc"}
    nxt["d1"] = 1800
    asks, running = {}, {}
    o = dict(asks=0, refused=0, granted=0, dl=0)
    for now in range(hours * 3600):
        for b, end in list(running.items()):
            if end <= now:
                del running[b]
                c.done(asks.pop(b), now)
                nxt[b] = now + (60 if b == "d1" else 5)
        for b, at in list(nxt.items()):
            if at is None or at > now or b in asks:
                continue
            nxt[b] = None
            o["asks"] += b == "d1"
            try:
                a = asks[b] = c.want(b[0], b, 1800, now, fleet_min=1)
                if b == "d1":
                    o["dl"] = max(o["dl"], a.dl)
            except Refuse:
                o["refused"] += b == "d1"
                nxt[b] = now + (60 if b == "d1" else 5)
        for a, kind in c.assign(now):
            if kind == "grant":
                o["granted"] += a.box == "d1"
                running[a.box] = now + (60 if a.box == "d1" else rng.randint(60, 200))
    o["breaks"] = c.breaks + len(c.overdue(hours * 3600))
    o["gp"] = c.gp
    return o


refd = askd = brk = grd = dlw = 0
for seed in range(2 if quick else 6):
    o = late_fleet(seed)
    refd += o["refused"]
    askd += o["asks"]
    brk += o["breaks"]
    grd += o["granted"]
    dlw = max(dlw, o["dl"])
print("late-fleet | d asks %d, refused %d, granted %d, worst bound %ds, breaks %d; table %s" % (
    askd, refd, grd, dlw, brk, o["gp"]))
t("late-fleet-joins-the-table", {"a": 1, "b": 1, "c": 0, "d": 0}, o["gp"])
t("late-fleet-served-within-its-bound", (True, 0, True), (grd > 0, brk, dlw < 1800))


# --- the socket ----------------------------------------------------------------
def roster(d, lines):
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "fleet.roster"), "w") as f:
        f.write(lines)


FA = os.path.join(TMP, "fa")
roster(FA, "b1 claude builder\nb2 claude builder\nr1 claude reviewer\n")
ME = os.getpid()
peer_ok = {"on": True}
S = pushsched.Scheduler(lambda pid: peer_ok.get("fleet", ("fa", FA)) if pid == ME and peer_ok["on"] else None,
                        state=TMP, mins={"fa": 1}, fast=1, long=1, log=lambda m: None)
t("sched-starts", True, S.start())
# The scheduler's own clock is monotonic by default (the front passes none):
# a wall-clock step neither ages a wait nor stretches a lease (round 2, N-3).
t("sched-clock-is-monotonic", True, S.clock is time.monotonic)
S2 = pushsched.Scheduler(lambda pid: None, state=TMP, mins={}, fast=1, long=1, log=lambda m: None)
t("sched-singleton", False, S2.start())


def ask(box, wait=1800, size=0, long=False):
    cl = pushsched.Client(path=pushsched.sock_path(TMP))
    cl.want(box, wait, size=size, long=long)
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
r1 = ask("r1", 3600, size=BIG)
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
# P-A: a reviewer's small push starts fast; a wait too short is said so.
rv = ask("r1")
t("sched-reviewer-small-push-fast", "F", rv.grant(5)["lane"])
rv.done()
rv.close()
short = ask("b2", 100)
t("sched-wait-too-short-said", "wait", gate_of(lambda: short.grant(5)))
short.close()
# I-3: a fleet the scheduler did not know joins on its first ask, with its
# fleet.conf minimum; the status file says the table.
FL = os.path.join(TMP, "fl")
roster(FL, "n1 claude reviewer\n")
with open(os.path.join(FL, "fleet.conf"), "w") as f:
    f.write("HOST_MIRROR=1\nFLEET_PUSH_FAST_MIN=0\n")
peer_ok["fleet"] = ("fl", FL)
late = ask("n1")
t("sched-late-fleet-granted", "F", late.grant(5)["lane"])
with S.cv:
    t("sched-late-fleet-joins-with-its-min", (0, True), (S.core.mins.get("fl"), "fl" in S.core.joined))
late.done()
late.close()
peer_ok.pop("fleet")
# The front's tick writes it (within a second of the change; not called here).
status, end = "", time.monotonic() + 10
while "fl=0" not in status and time.monotonic() < end:
    time.sleep(0.2)
    try:
        status = open(os.path.join(pushsched.sched_dir(TMP), "status")).read()
    except OSError:
        pass
# FAST 1: C1 leaves no guarantee once a second fleet is in the table, and
# the status file says so for the fleet that asked for one (C6).
# I-11: the floor says its scratch; the front keeps it only under <state>/pushes.
sc = ask("b2")
sc.grant(5)


def lease_scratch():
    with S.cv:
        return [x.scratch for x in S.core.leases() if x.box == "b2"]


sc.scratch("/etc")
sc.scratch(os.path.join(TMP, "pushes", "f", "r9"))
got, end = [], time.monotonic() + 10
while got != [os.path.realpath(os.path.join(TMP, "pushes", "f", "r9"))] and time.monotonic() < end:
    time.sleep(0.1)
    got = lease_scratch()
t("sched-scratch-kept-under-pushes", [os.path.realpath(os.path.join(TMP, "pushes", "f", "r9"))], got)
sc.scratch("/etc")
time.sleep(0.5)
t("sched-scratch-outside-ignored", got, lease_scratch())
sc.done()
sc.close()


def raw_want(body):
    cl = pushsched.Client(path=pushsched.sock_path(TMP))
    conn = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    conn.connect(pushsched.sock_path(TMP))
    pushsched._send(conn, dict({"op": "want", "box": "b2", "wait_s": 1800}, **body))
    cl.conn, cl.rd = conn, pushsched.LineReader(conn)
    return cl


for name, body in (("str", {"size": "5"}), ("bool", {"size": True}), ("negative", {"size": -1}),
                   ("past", {"size": pushsched.SIZE_MAX + 1}), ("long-str", {"size": 0, "long": "yes"})):
    bad = raw_want(body)
    t("sched-size-checked[%s]" % name, "host", gate_of(lambda: bad.grant(5)))
    bad.close()
t("sched-status-written", (True, True, True), (status.startswith("pushes: fast 0/1 busy"),
                                               "guarantees fa=0 fl=0" in status,
                                               "fleet fa asks for 1 guaranteed fast slot(s) and gets 0" in status))
# N9: a restart refuses a waiting ask `host`; nothing was pushed.
# b1 holds the long slot (a big push), b2 the fast one.
hold = ask("b1", 3600, size=BIG)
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
FE = os.path.join(TMP, "fe")
os.makedirs(FE)
with open(os.path.join(FE, "fleet.conf"), "w") as f:
    f.write("HOST_MIRROR=1\n")
# P-A: every role pushes, so any member counts; an empty roster joins later.
t("fleet-mins-switch-and-a-member", {"fb": 2, "fc": 1, "fd": 1}, pushsched.fleet_mins(
    [("fa", FA), ("fb", FB), ("fc", FC), ("fd", FD), ("fe", FE)], 3))

# I-11: the disk check charges a run under way only what it may still write;
# a file hardlinked from the host's copy is no new disk.
DK = os.path.join(TMP, "pushes", "f1")
scr = []
for i in range(3):
    d = os.path.join(DK, "push.%d" % i)
    os.makedirs(os.path.join(d, "r.git"))
    with open(os.path.join(d, "in.bundle"), "wb") as f:
        f.write(os.urandom(600 * 1024))
    scr.append(d)
os.link(os.path.join(scr[0], "in.bundle"), os.path.join(TMP, "copy-pack"))
w0, w1 = pushsched.written(scr[0]), pushsched.written(scr[1])
t("written-counts-own-files-only", (0, True), (w0, 600 * 1024 <= w1 <= 700 * 1024))
t("written-gone-is-unknown", None, pushsched.written(os.path.join(DK, "none")))
MB = 1024 * 1024
t("unwritten-charges-what-is-left", (MB, 2 * MB - w1, 3 * MB),
  (pushsched.unwritten(MB, [scr[0]], 1), pushsched.unwritten(MB, [scr[1], None], 2),
   pushsched.unwritten(MB, [], 3)))
DS = pushsched.Scheduler(lambda pid: None, state=TMP, fast=3, long=1, push_disk=MB, min_free=0, log=lambda m: None)
real_du = shutil.disk_usage
shutil.disk_usage = lambda p: real_du(p)._replace(free=int(2.5 * MB))
t("disk-fits-what-runs-wrote", (True, False), (DS._disk_ok(2, scr[1:]), DS._disk_ok(2, [])))
shutil.disk_usage = real_du

shutil.rmtree(TMP, ignore_errors=True)
print("pushsched: passed %d, failed %d" % (passed, len(failures)))
sys.exit(1 if failures else 0)
