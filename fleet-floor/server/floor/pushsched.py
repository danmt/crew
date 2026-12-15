"""The host's one push scheduler (#1024 PR 3a): who pushes next, host-wide.

Every fleet's floor takes a member's push ask (floor/hostpush.py: the form,
the member's credential, its fork) and then asks THIS scheduler for a slot
before it touches the box's bundle. One scheduler runs per host, in the
front floor (the process that owns the port), behind a singleton lock; every
fleet's child floor reaches it over a unix socket under the host's state.

THE RULE (SC3, with a guaranteed fast slot per fleet, plan r3 §A.2, the
operator's rulings (ii) and P-A of 2026-12-15):

  Slots. FAST fast slots and LONG long slots (host.conf HOST_PUSH_FAST,
  HOST_PUSH_LONG; 3 and 1). The LANE comes from the size the ask carries
  (the box made its bundle before it asked): at most FAST_BYTES starts fast,
  from ANY role (P-A); past it, or an ask that says `long`, starts long. A
  fast run may do FAST_S of host work before its push to GitHub begins
  (push-recv.sh writes $WORK/pushing), at most RUN_FAST in all. A fast run
  cut at FAST_S before `pushing`, or whose bundle turns out past FAST_BYTES
  (a size it did not say: a strike), moves to the long lane inside the
  scheduler with a NEW `e` when the long lane can still start it within the
  box's wait; else it is answered `long` at once, and the box asks again as
  a long push with its long wait (HOST_PUSH_LONG_WAIT_S). Nothing marks a
  box: its next ask starts in the lane its size says. A long run holds its
  slot at most RUN_MAX.

  Class. An ask is `under` when its box used the host's slots less than its
  share in the last WIN seconds (n x WIN / max(active boxes, n)), else
  `over`.

  The guarantee. FLEET_PUSH_FAST_MIN (fleet.conf, default 1) fast slots that
  a fleet's boxes can always get WHEN THEY ASK: a priority on the next freed
  slot, never a reservation, so an idle fleet holds no slot, disk or memory.
  When the minimums leave no slot shared for some fleet, FAST - 1 is
  apportioned (largest remainder, ties by fleet id): FAST - G_o >= 1 for
  every fleet (architect r3 C1). A fleet the scheduler did not know at its
  start (made later, or with no member then) joins the table on its first
  ask, with its fleet.conf minimum, and the table is apportioned again
  (C6): its guarantee counts from that ask, as any fleet's does (ii). A
  fleet whose g' the new table lowers has its waiting asks counted as
  exceptions to their bound (the table changed under them), logged.

  The epoch (ruling (ii)). A fleet's guarantee starts when it starts asking:
  a fleet is ACTIVE while it has a fast ask waiting or a fast run under way;
  its activation is the ask ORDER (e, seq) of the ask that made it active,
  never a bare timestamp (C4). Its sticky and guarantee grants never
  overtake an under fast ask of another fleet that joined before that
  activation. guarantee() is the one seam both the deadline and the grant
  filter read.

  Order when a fast slot frees: sticky (the fleet whose run freed it, if it
  is below g' and has an under ask), guarantee (the oldest under ask of a
  fleet below g'), shared (the oldest under ask host-wide), over (by use plus
  STRIKE_USAGE_S a recent strike, then age). Within a fleet, oldest first.
  A long slot: under by age (FIFO), then over by use.

  The bound, fixed at `e` for an under fast ask of fleet f:
    K   = fast runs under way + under fast asks ahead, host-wide
    K_f = the same, fleet f only
    G_o = the guarantees of the OTHER fleets active at e
    P   = the latest e + dl of the other fleets' under fast asks older than
          f's activation (e when none)
    B_host  = floor(K / (FAST - G_o)) x HOLD_FAST
    B_fleet = (P - e) + HOLD_FAST + floor(K_f / g'_f) x HOLD_FAST   when P > e
            = floor(K_f / g'_f) x HOLD_FAST + (HOLD_FAST if f runs < g'_f)  else
              (none when g'_f = 0)
    dl = min(B_host, B_fleet)
  For an under long ask: K_L = long runs under way + under long asks ahead
  (FIFO), dl = floor(K_L / LONG) x HOLD_LONG. HOLD_* is the slot's real
  hold: the run's cap, the kill grace of `timeout -k`, and the probe period
  (C2).

  Admission instead of a drop. Every ask has a LAST START, fixed at `e`:
  e + what is left of the box's wait - HOLD - MARGIN_S, so a run it starts
  by then is answered while the box still waits. An ask whose wait cannot
  hold even one run (HOLD + MARGIN_S) is refused at once, `wait`, saying so.
  An under ask whose e + dl is past its last start is refused at once,
  `busy`, no strike, with the count ahead of it: nothing was pushed. An
  over ask has no bound; it is admitted only when its last start is at
  least one run (HOLD) away whenever its lane is full, so it never gives up
  before the run ahead of it can end. An under ask past its dl is logged
  "SC3 bound broken" and still granted in its turn. No ask is granted past
  its last start: an over ask is then refused `share`, and an under ask
  (possible only past its dl: a break, or an exception) `busy`, truthfully.
  A slot left idle by disk short of a push or by an orphaned slot lock is
  an EXCEPTION to the bound (C3), logged as such.

THE SLOT LIVES WITH THE PUSH. A granted floor takes
<state>/pushes/.slots/<slot> (flock) and passes the fd to push-recv.sh,
which runs under `timeout -k KILL_GRACE_S`: the lock is held exactly as long
as the push runs, whatever happens to the floor. A slot is free only when no
lease holds it AND a LOCK_NB probe succeeds; one held with no lease is an
orphan, busy and counted against the disk, probed again every PROBE_S.

THE PROTOCOL: newline JSON, lines of at most LINE_MAX, one ask a connection.
  floor -> {"op": "want", "box": B, "wait_s": N, "size": BYTES, "long": bool}
  sched -> {"op": "grant", "lease", "slot", "lane", "cap_s", "fast_s", "fast_bytes"}
         | {"op": "refuse", "gate", "reason"}
  floor -> {"op": "scratch", "path": P}                     (the run's scratch,
                                                            under the host's
                                                            pushes/: what it
                                                            wrote is not
                                                            charged twice)
         | {"op": "done", "cut": bool, "penalize": bool}   (cut: move to long;
                                                            a second grant or
                                                            refuse follows)
         | {"op": "orphan"}                                 (the slot's lock
                                                            was held: granted
                                                            again elsewhere)
The fleet is the peer's, by SO_PEERCRED at accept: a live child floor the
front started, or the front itself; never a field. The box must be on that
fleet's roster.

A restart refuses every waiting ask (the connections drop; each floor
answers `host`, "push again"): the one exception to the guarantee (N9).
"""

import errno
import fcntl
import json
import os
import select
import shutil
import socket
import struct
import threading
import time

FAST_S = 150
PUSH_S = 90
RUN_FAST = FAST_S + PUSH_S
RUN_MAX = 960
KILL_GRACE_S = 10
# `timeout` outlives the floor's own kill by this much, so the floor's kill decides.
TIMEOUT_SLACK_S = 5
PROBE_S = 5
HOLD_FAST = RUN_FAST + TIMEOUT_SLACK_S + KILL_GRACE_S + PROBE_S
HOLD_LONG = RUN_MAX + TIMEOUT_SLACK_S + KILL_GRACE_S + PROBE_S
# The fast lane's bundle, at most: crew-push.sh's FAST_BYTES is the same
# number (a box picks its own wait by it: HOST_PUSH_LONG_WAIT_S past it).
FAST_BYTES = 64 * 1024 * 1024
MARGIN_S = 120
WAIT_MIN_S, WAIT_MAX_S = 60, 7200
# The most a box may say its bundle is (hostpush.MAX_BUNDLE refuses past its
# own, smaller, cap; this one only keeps the number sane on the socket).
SIZE_MAX = 1 << 40
# A grant within a second of its bound is on time: the scheduler reads a real
# clock between the event that frees a slot and the grant it makes (an ask
# admitted on an idle host has a bound of 0 and is granted a moment later).
CLOCK_SLACK_S = 1
# How long a floor waits for the scheduler's `ok` to its last `done`.
DONE_WAIT_S = 10
# The active cap the share's window is sized for (HOST_MAX_PUSHERS, PR 3a
# part 2): WIN = max(1800, RUN_FAST x C / FAST).
ACTIVE_CAP = 12
STRIKE_WINDOW_S = 3600
STRIKE_USAGE_S = 300
FAST_DEFAULT, LONG_DEFAULT, MIN_DEFAULT = 3, 1, 1
FAST_MAX, LONG_MAX = 16, 8
LINE_MAX = 1024
MAX_CONN = 64
WANT_WAIT_S = 10
# The scheduler's status line (pushes/.sched/status), rewritten when it
# changes and at least this often while the scheduler runs.
STATUS_EVERY_S = 60
INF = float("inf")


class Refuse(Exception):
    def __init__(self, gate, reason):
        Exception.__init__(self, reason)
        self.gate, self.reason = gate, reason


def apportion(mins, fast):
    """{fleet: g'} from {fleet: FLEET_PUSH_FAST_MIN}: each min as asked when
    every fleet still has a shared slot left (FAST - G_o >= 1, C1), else
    FAST - 1 apportioned by largest remainder, ties by fleet id."""
    mins = {f: max(0, min(int(m), fast)) for f, m in mins.items()}
    order = sorted(mins)
    tot = sum(mins.values())
    if not order or tot - min(mins.values()) <= fast - 1:
        return dict(mins)
    share = fast - 1
    q = {f: mins[f] * share / tot for f in order}
    g = {f: int(q[f]) for f in order}
    rest = share - sum(g.values())
    for f in sorted(order, key=lambda f: (-(q[f] - g[f]), order.index(f)))[:rest]:
        g[f] += 1
    return g


def hold_of(lane):
    return HOLD_FAST if lane == "F" else HOLD_LONG


def lane_of(size, long=False):
    """The lane an ask starts in: by the size it says (P-A: any role)."""
    return "L" if long or size > FAST_BYTES else "F"


class Ask(object):
    __slots__ = ("fleet", "box", "e", "seq", "lane", "cls", "dl", "wait_s", "t_in", "state", "slot", "lease",
                 "gate", "reason", "last", "exc", "granted_at", "scratch")

    def __init__(self, fleet, box, wait_s, t_in):
        self.fleet, self.box, self.wait_s, self.t_in = fleet, box, wait_s, t_in
        self.e = self.seq = self.lane = self.cls = self.dl = self.slot = self.lease = self.scratch = None
        self.state, self.gate, self.reason, self.last, self.exc, self.granted_at = "new", "", "", None, False, None

    @property
    def key(self):
        return (self.e, self.seq)

    @property
    def who(self):
        return (self.fleet, self.box)


class Core(object):
    """The rule, with no threads and no I/O but the two it is handed: PROBE
    (slot -> its lock is free) and DISK_OK (pushes counted, the scratches of
    the runs under way -> one more fits). Every method takes NOW; the caller
    holds the lock."""

    def __init__(self, mins=None, fast=FAST_DEFAULT, long=LONG_DEFAULT, cap=ACTIVE_CAP,
                 probe=None, disk_ok=None, log=None):
        self.fast, self.long = fast, long
        self.mins = {f: max(0, min(int(m), fast)) for f, m in (mins or {}).items()}
        self.gp = apportion(self.mins, fast)
        self.joined = set()
        self.win = max(1800, RUN_FAST * cap // max(fast, 1))
        self.slots = dict([("F%d" % i, None) for i in range(fast)] + [("L%d" % i, None) for i in range(long)])
        self.freed_by = {}
        self.orphans = set()
        self.elig = {}
        self.runs = {}
        self.strikes = {}
        self.alpha = {}
        self.seq = 0
        self.lease_n = 0
        self.probe = probe or (lambda slot: True)
        self.disk_ok = disk_ok or (lambda counted, scratches=(): True)
        self.log = log or (lambda text: None)
        self.breaks = 0
        self.exceptions = 0
        self.refused = []

    # -- what the ledger says -------------------------------------------------

    def used(self, who, now):
        keep, s = [], 0.0
        for r in self.runs.get(who, ()):
            end = now if r[1] is None else r[1]
            if r[1] is None or end > now - self.win:
                keep.append(r)
            s += max(0.0, min(end, now) - max(r[0], now - self.win))
        if who in self.runs:
            self.runs[who] = keep
        return s

    def strikes_of(self, who, now):
        st = [t for t in self.strikes.get(who, ()) if 0 <= now - t < STRIKE_WINDOW_S]
        if who in self.strikes:
            self.strikes[who] = st
        return len(st)

    def leases(self, lane=None):
        return [a for a in self.slots.values() if a is not None and (lane is None or a.lane == lane)]

    def frun(self, fleet):
        return sum(1 for a in self.leases("F") if a.fleet == fleet)

    def active(self, fleet):
        """A fleet is active while it has a fast run under way or a fast ask
        waiting."""
        return self.frun(fleet) > 0 or any(a.lane == "F" and a.fleet == fleet for a in self.elig.values())

    def join(self, fleet, fleet_min, now):
        """A fleet not in the table asks for the first time (C6, ruling
        (ii)): it joins with FLEET_MIN and the table is apportioned again.
        A fleet whose g' the new table lowers has its waiting asks made
        exceptions to their bound: the table changed under them."""
        if fleet in self.mins:
            return
        self.mins[fleet] = max(0, min(int(fleet_min), self.fast))
        self.joined.add(fleet)
        old, self.gp = self.gp, apportion(self.mins, self.fast)
        lowered = sorted(f for f in old if self.gp.get(f, 0) < old[f])
        for a in self.elig.values():
            if a.fleet in lowered:
                a.exc = True
        self.log("push: fleet %s joined the push scheduler on its first ask (minimum %d): guarantees %s%s" % (
            fleet, self.mins[fleet], ", ".join("%s=%d" % kv for kv in sorted(self.gp.items())),
            "; lowered for %s (their waiting pushes are exceptions to the bound)" % ", ".join(lowered)
            if lowered else ""))

    def guarantee(self, fleet, key=None):
        """THE ONE SEAM of the per-fleet guarantee (ruling (ii), the epoch):
        (G_o, P, blocked) for FLEET. G_o: the guarantees of the other fleets
        active now. P: the latest absolute deadline of the other fleets'
        under fast asks that joined before FLEET's activation (KEY's e when
        none). blocked: such an ask still waits, so FLEET's sticky and
        guarantee grants may not overtake it."""
        go = sum(g for f, g in self.gp.items() if f != fleet and g and self.active(f))
        alpha = self.alpha.get(fleet)
        older = [a for a in self.elig.values()
                 if alpha is not None and a.lane == "F" and a.cls == "U" and a.fleet != fleet
                 and a.key < alpha and a.dl is not None]
        e = key[0] if key else 0
        p = max([a.e + a.dl for a in older] + [e])
        return go, p, bool(older)

    def ahead(self, a):
        """(K, K_f): the runs of A's lane under way and the under asks of its
        lane ahead of it; host-wide, and A's fleet only."""
        before = [x for x in self.elig.values() if x is not a and x.lane == a.lane and x.cls == "U" and x.key < a.key]
        runs = self.leases(a.lane)
        return (len(runs) + len(before),
                sum(1 for x in runs if x.fleet == a.fleet) + sum(1 for x in before if x.fleet == a.fleet))

    def deadline(self, a):
        k, kf = self.ahead(a)
        if a.lane == "L":
            return (k // self.long) * HOLD_LONG
        go, p, _ = self.guarantee(a.fleet, a.key)
        m = self.fast - go
        bh = (k // m) * HOLD_FAST if m > 0 else INF
        g = self.gp.get(a.fleet, 0)
        if not g:
            bf = INF
        elif p > a.e:
            bf = (p - a.e) + HOLD_FAST + (kf // g) * HOLD_FAST
        else:
            bf = (kf // g) * HOLD_FAST + (HOLD_FAST if self.frun(a.fleet) < g else 0)
        return min(bh, bf)

    # -- an ask joins ---------------------------------------------------------

    def want(self, fleet, box, wait_s, now, size=0, long=False, fleet_min=None):
        """An admitted Ask, or Refuse (at once: no strike). The lane is the
        size's (P-A); FLEET_MIN: the fleet's FLEET_PUSH_FAST_MIN, for a fleet
        not yet in the table (C6)."""
        who = (fleet, box)
        if who in self.elig or any(a.who == who for a in self.leases()):
            raise Refuse("busy", "this box has a push with the host already; wait for its answer")
        if fleet not in self.mins:
            self.join(fleet, MIN_DEFAULT if fleet_min is None else fleet_min, now)
        a = Ask(fleet, box, wait_s, now)
        return self._admit(a, lane_of(size, long), now, wait_s)

    def _admit(self, a, lane, now, wait_left):
        hold = hold_of(lane)
        if wait_left < hold + MARGIN_S:
            a.state = "refused"
            self.log("push: admission refused %s/%s lane %s: its wait %ds is under one run's %ds" % (
                a.fleet, a.box, lane, wait_left, hold + MARGIN_S))
            self.refused.append((now, a.fleet, a.box, lane))
            raise Refuse("wait", "this push waits %ds for the host, and a %s push needs at least %ds (one run, %ds,"
                                 " and %ds to answer); nothing was pushed: raise %s" % (
                                     max(0, int(wait_left)), "fast" if lane == "F" else "long", hold + MARGIN_S,
                                     hold, MARGIN_S, "CREW_PUSH_WAIT_S" if lane == "F" else "HOST_PUSH_LONG_WAIT_S"))
        self.seq += 1
        a.e, a.seq, a.lane, a.state, a.exc = now, self.seq, lane, "eligible", False
        a.last = now + wait_left - hold - MARGIN_S
        if lane == "F" and not self.active(a.fleet):
            self.alpha[a.fleet] = a.key
        n = self.fast if lane == "F" else self.long
        boxes = set(self.elig) | {x.who for x in self.leases()} | {w for w in self.runs if self.used(w, now) > 0}
        act = len(boxes | {a.who})
        share = n * self.win / max(act, n)
        a.cls = "U" if self.used(a.who, now) < share else "O"
        self.elig[a.who] = a
        if a.cls == "U":
            a.dl = self.deadline(a)
            if a.e + a.dl > a.last:
                self._refuse_admission(a, now, wait_left)
                k, kf = self.ahead(a)
                if lane == "F":
                    raise Refuse("busy", "%d pushes are ahead of yours (%d in your fleet); nothing was pushed;"
                                         " push again in a few minutes" % (k, kf))
                raise Refuse("busy", "%d long pushes are ahead of yours, each up to %ds, past what this push waits"
                                     " (%ds); nothing was pushed: push again later, or split it" % (
                                         k, HOLD_LONG, max(0, int(wait_left))))
        else:
            a.dl = None
            # Never give up before the run ahead of it can end (I-1).
            full = sum(1 for s in self.slots if s[0] == lane and not self._slot_free(s)) >= n
            if full and a.last - now < hold:
                self._refuse_admission(a, now, wait_left)
                raise Refuse("share", "this box pushed more than its share lately, and this push waits %ds, less"
                                      " than the run ahead of it may take and its own (%ds); nothing was pushed;"
                                      " push again later" % (max(0, int(wait_left)), 2 * hold + MARGIN_S))
        return a

    def _refuse_admission(self, a, now, wait_left):
        del self.elig[a.who]
        a.state = "refused"
        k, kf = self.ahead(a)
        go = self.guarantee(a.fleet, a.key)[0] if a.lane == "F" else 0
        self.log("push: admission refused %s/%s lane %s class %s (K %d, K_f %d, G_o %d, dl %s, wait %ds)" % (
            a.fleet, a.box, a.lane, a.cls, k, kf, go,
            "none" if a.dl is None else ("inf" if a.dl == INF else "%ds" % a.dl), wait_left))
        self.refused.append((now, a.fleet, a.box, a.lane))

    # -- slots ----------------------------------------------------------------

    def _slot_free(self, s):
        return self.slots[s] is None and s not in self.orphans

    def reprobe(self, now):
        for s in sorted(self.orphans):
            if self.slots[s] is None and self.probe(s):
                self.orphans.discard(s)
                self.log("push: slot %s's lock was let go; the slot is free again" % s)

    def _pick_fast(self, freed_by, now):
        c = [a for a in self.elig.values() if a.lane == "F"]
        if not c:
            return None
        under = sorted((a for a in c if a.cls == "U"), key=lambda a: a.key)
        if freed_by is not None and self.frun(freed_by) < self.gp.get(freed_by, 0) \
                and not self.guarantee(freed_by)[2]:
            mine = [a for a in under if a.fleet == freed_by]
            if mine:
                return mine[0]
        for a in under:
            if self.frun(a.fleet) < self.gp.get(a.fleet, 0) and not self.guarantee(a.fleet)[2]:
                return a
        if under:
            return under[0]
        return min(c, key=lambda a: (self.used(a.who, now) + STRIKE_USAGE_S * self.strikes_of(a.who, now), a.key))

    def _pick_long(self, now):
        c = [a for a in self.elig.values() if a.lane == "L"]
        if not c:
            return None
        under = sorted((a for a in c if a.cls == "U"), key=lambda a: a.key)
        if under:
            return under[0]
        return min(c, key=lambda a: (self.used(a.who, now) + STRIKE_USAGE_S * self.strikes_of(a.who, now), a.key))

    def assign(self, now):
        """Grant every slot that can be granted; refuse what is past its last
        start. [(ask, "grant"|"refuse")]."""
        out = []
        for a in list(self.elig.values()):
            if now > a.last:
                del self.elig[a.who]
                a.state = "refused"
                if a.cls == "O":
                    a.gate = "share"
                    a.reason = ("this box pushed more than its share lately and its push could not start in time;"
                                " nothing was pushed; push again later")
                else:
                    a.gate = "busy"
                    if a.exc:
                        self.exceptions += 1
                        why = "a slot sat idle (its lock held after its push, or the disk short of a push)"
                    else:
                        self.breaks += 1
                        why = "the host fell behind its bound"
                    self.log("push: %s/%s refused at its last start, %ds past its bound %ds: %s" % (
                        a.fleet, a.box, now - a.e - a.dl, a.dl, "an exception" if a.exc else "SC3 bound broken"))
                    a.reason = ("%s, so this push could not start while you wait; nothing was pushed;"
                                " push again" % why)
                out.append((a, "refuse"))
        counted = len(self.leases()) + len(self.orphans)
        disk = None
        freed = [s for s in self.freed_by if s.startswith("F")]
        names = freed + [s for s in sorted(self.slots) if s.startswith("F") and s not in freed] + \
            [s for s in sorted(self.slots) if s.startswith("L")]
        for s in names:
            lane = s[0]
            if not any(a.lane == lane for a in self.elig.values()):
                continue
            if not self._slot_free(s):
                if self.slots[s] is None:
                    self._idle(lane)
                continue
            if disk is None:
                disk = self.disk_ok(counted, [x.scratch for x in self.leases()])
            if not disk:
                self._idle(lane)
                continue
            a = self._pick_fast(self.freed_by.get(s), now) if lane == "F" else self._pick_long(now)
            if a is None:
                continue
            self._grant(a, s, now)
            counted += 1
            disk = None
            out.append((a, "grant"))
        self.freed_by.clear()
        return out

    def _idle(self, lane):
        """A slot of LANE sits idle (an orphan's lock, disk short): every ask
        of the lane waiting now is past the proof's reach (C3)."""
        for a in self.elig.values():
            if a.lane == lane:
                a.exc = True

    def _grant(self, a, s, now):
        del self.elig[a.who]
        waited = now - a.e
        if a.cls == "U" and a.dl is not None and waited > a.dl + CLOCK_SLACK_S:
            if a.exc:
                self.exceptions += 1
                self.log("push: %s/%s waited %ds past its bound %ds while a slot sat idle (an orphaned slot"
                         " lock, or the disk short of a push) or the guarantees changed: an exception to the"
                         " bound, not a break" % (a.fleet, a.box, waited, a.dl))
            else:
                self.breaks += 1
                self.log("push: SC3 bound broken: %s/%s waited %ds, bound %ds" % (a.fleet, a.box, waited, a.dl))
        self.lease_n += 1
        a.state, a.slot, a.lease, a.granted_at, a.scratch = "granted", s, self.lease_n, now, None
        self.slots[s] = a
        self.runs.setdefault(a.who, []).append([now, None])

    def _close(self, a, now):
        r = self.runs.get(a.who)
        if r and r[-1][1] is None:
            r[-1][1] = max(now, r[-1][0])
        s = a.slot
        if s is not None and self.slots.get(s) is a:
            self.slots[s] = None
            if s.startswith("F"):
                self.freed_by[s] = a.fleet
            if not self.probe(s):
                self.orphans.add(s)
                self.log("push: slot %s's lock is still held after its push ended: busy until it is let go" % s)
        a.slot = a.scratch = None

    def done(self, a, now, cut=False, penalize=False):
        """A granted run ended; PENALIZE: a strike. CUT (a fast run, before
        its push began, or its bundle too big for the fast lane): moved to
        long with a new e when the long lane can still start it within the
        box's wait (the moved Ask), else Refuse `long`: the box asks again as
        a long push, with its long wait. Else None."""
        lane = a.lane
        self._close(a, now)
        a.state = "done"
        if penalize:
            self.strikes.setdefault(a.who, []).append(now)
        if cut and lane == "F":
            try:
                return self._admit(a, "L", now, a.wait_s - (now - a.t_in))
            except Refuse as e:
                self.log("push: %s/%s cut from the fast lane; the long lane cannot start it within its wait (%s):"
                         " answered `long`" % (a.fleet, a.box, e.gate))
                raise Refuse("long", "this push needs the long lane (past %ds of the host's checks, or past"
                                     " %d MiB), and cannot start there within this ask's wait; nothing was pushed;"
                                     " it is asked again as a long push" % (FAST_S, FAST_BYTES >> 20))
        return None

    def scratch(self, a, path):
        """The granted run's scratch directory, for the disk check."""
        if a.state == "granted":
            a.scratch = path

    def orphan_return(self, a, now):
        """The granted floor found the slot's lock held: the slot is an
        orphan; the ask waits again at its own e."""
        s = a.slot
        if s is not None and self.slots.get(s) is a:
            self.slots[s] = None
            self.orphans.add(s)
        r = self.runs.get(a.who)
        if r and r[-1][1] is None and r[-1][0] == a.granted_at:
            r.pop()
        a.slot, a.lease, a.state, a.scratch = None, None, "eligible", None
        a.exc = True
        self.elig[a.who] = a

    def abandon(self, a, now):
        """The floor went away (its connection closed): an eligible ask is
        removed; a granted run is closed, charged, no penalty."""
        if a.state == "eligible" and self.elig.get(a.who) is a:
            del self.elig[a.who]
        elif a.state == "granted":
            self._close(a, now)
        a.state = "gone"

    def overdue(self, now):
        """Under asks still waiting past their bound (C7)."""
        return [a for a in self.elig.values()
                if a.cls == "U" and a.dl is not None and now - a.e > a.dl + CLOCK_SLACK_S]

    def stats(self, now):
        def lane(l):
            return {"slots": sum(1 for s in self.slots if s[0] == l),
                    "busy": sum(1 for s in self.slots if s[0] == l and (self.slots[s] is not None or s in self.orphans)),
                    "waiting": sum(1 for a in self.elig.values() if a.lane == l)}
        waits = [now - a.e for a in self.elig.values()]
        return {"fast": lane("F"), "long": lane("L"), "longest_wait_s": int(max(waits)) if waits else 0,
                "guarantees": [{"fleet": f, "min": self.mins.get(f, 0), "apportioned": g, "running": self.frun(f),
                                "active": self.active(f), "joined": f in self.joined}
                               for f, g in sorted(self.gp.items())],
                "orphans": sorted(self.orphans), "breaks": self.breaks, "exceptions": self.exceptions}


def _clean(text):
    return "".join(c for c in str(text) if " " <= c <= "~")[:64]


def status_lines(st):
    """The scheduler's state as the operator reads it (the host's own
    numbers and fleet ids only): one line, then one per fleet whose
    guarantee is short of its minimum (C6)."""
    def lane(name, d):
        return "%s %d/%d busy, %d waiting" % (name, d["busy"], d["slots"], d["waiting"])
    g = " ".join("%s=%d%s" % (_clean(x["fleet"]), x["apportioned"], "(%d running)" % x["running"] if x["running"]
                              else "") for x in st["guarantees"]) or "none"
    out = ["pushes: %s; %s; longest wait %ds; guarantees %s%s" % (
        lane("fast", st["fast"]), lane("long", st["long"]), st["longest_wait_s"], g,
        "; orphaned slots %s" % ",".join(st["orphans"]) if st["orphans"] else "")]
    for x in st["guarantees"]:
        if x["apportioned"] < x["min"]:
            out.append("pushes: fleet %s asks for %d guaranteed fast slot(s) and gets %d%s: the minimums leave"
                       " some fleet no shared slot; raise HOST_PUSH_FAST or lower a FLEET_PUSH_FAST_MIN" % (
                           _clean(x["fleet"]), x["min"], x["apportioned"],
                           " (it joined after the floor started)" if x["joined"] else ""))
    return out


# --------------------------------------------------------------------------
# configuration: host.conf and every fleet's fleet.conf, read at start only
# --------------------------------------------------------------------------

def _read_kv(path):
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if s and not s.startswith("#") and "=" in s:
                    k, v = s.split("=", 1)
                    out[k.strip()] = v.strip().strip("\"'")
    except OSError:
        pass
    return out


def host_conf_path():
    """policy.sh's policy_file, resolved the same way."""
    explicit = os.environ.get("CREW_HOST_CONF")
    if explicit:
        return explicit
    from floor import engine
    from floor.fleets import service_conf_value
    if service_conf_value("CREW_SERVICE_USER") is not None:
        return os.path.join(engine.data_dir(), "host.conf")
    return os.path.join(engine.host_state_dir(), "host.conf")


def _int_in(v, lo, hi, default):
    return int(v) if isinstance(v, str) and v.isascii() and v.isdigit() and lo <= int(v) <= hi else default


def host_slots(conf=None):
    kv = _read_kv(conf or host_conf_path())
    return (_int_in(kv.get("HOST_PUSH_FAST"), 1, FAST_MAX, FAST_DEFAULT),
            _int_in(kv.get("HOST_PUSH_LONG"), 1, LONG_MAX, LONG_DEFAULT))


def roster_roles(d):
    """{box: role} from DIR's fleet.roster."""
    out = {}
    try:
        with open(os.path.join(d, "fleet.roster"), encoding="utf-8") as f:
            for line in f:
                p = line.split()
                if len(p) >= 3 and not p[0].startswith("#"):
                    out[p[0]] = p[2]
    except OSError:
        pass
    return out


def fleet_min(d, fast):
    """DIR's FLEET_PUSH_FAST_MIN, 0 to FAST; a bad value is the default."""
    from floor import ghread
    return _int_in(ghread._conf_value("FLEET_PUSH_FAST_MIN", d) or str(MIN_DEFAULT), 0, fast, MIN_DEFAULT)


def fleet_mins(fleets, fast):
    """{fleet: FLEET_PUSH_FAST_MIN} over FLEETS [(id, dir)] with the switch
    on and a member on the roster (every role pushes, P-A). A fleet left out
    joins on its first ask (Core.join)."""
    from floor import ghread
    out = {}
    for fid, d in fleets:
        if not fid or ghread._conf_value("HOST_MIRROR", d) != "1":
            continue
        if not roster_roles(d):
            continue
        out[fid] = fleet_min(d, fast)
    return out


# --------------------------------------------------------------------------
# the host's side: the socket, the singleton lock, the slot locks
# --------------------------------------------------------------------------

def sched_dir(state=None):
    if state is None:
        from floor import engine
        state = engine.host_state_dir()
    return os.path.join(state, "pushes", ".sched")


def slots_dir(state=None):
    return os.path.join(os.path.dirname(sched_dir(state)), ".slots")


def sock_path(state=None):
    return os.path.join(sched_dir(state), "sock")


def slot_path(slot, state=None):
    return os.path.join(slots_dir(state), slot)


def probe_slot(path):
    """True when no process holds PATH's lock (one may take it)."""
    try:
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False
    finally:
        os.close(fd)


def take_slot(path):
    """An fd holding PATH's lock (the caller passes it to push-recv.sh and
    closes it), or None when another holds it."""
    try:
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    except OSError:
        return None
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fd
    except OSError:
        os.close(fd)
        return None


# The most entries written() walks in one scratch: past it, the scratch is
# charged in full (a push's scratch is a bare clone with hardlinked packs,
# a bundle, a fetch and the gate's two files: a few hundred entries).
WALK_MAX = 20000


def written(path):
    """The bytes PATH's run has written to the disk so far: the blocks of
    its own files (a file hardlinked from the host's copy is not new disk),
    or None when it cannot be told (gone, or past WALK_MAX entries)."""
    total, seen, stack = 0, 0, [path]
    try:
        while stack:
            with os.scandir(stack.pop()) as it:
                for e in it:
                    seen += 1
                    if seen > WALK_MAX:
                        return None
                    st = e.stat(follow_symlinks=False)
                    if e.is_dir(follow_symlinks=False):
                        stack.append(e.path)
                    elif st.st_nlink == 1:
                        total += st.st_blocks * 512
    except OSError:
        return None
    return total


def unwritten(push_disk, scratches, counted):
    """What COUNTED pushes under way may still write: PUSH_DISK each, less
    what each has written already (its scratch, when the floor said it); a
    run with no scratch known, or an orphaned slot, is charged in full."""
    known = [s for s in scratches if s]
    owe = (counted - len(known)) * push_disk
    for s in known:
        w = written(s)
        owe += push_disk if w is None else max(0, push_disk - w)
    return owe


def _send(conn, obj):
    data = (json.dumps(obj, sort_keys=True) + "\n").encode()
    if len(data) > LINE_MAX:
        data = (json.dumps({"op": obj.get("op", "refuse"), "gate": "host", "reason": "reply too long"}) + "\n").encode()
    conn.sendall(data)


class LineReader(object):
    """Lines of at most LINE_MAX bytes from a socket, each by a deadline."""

    def __init__(self, conn):
        self.conn, self.buf = conn, b""

    def readline(self, timeout, stop=None):
        """The next line's JSON object; None on EOF, timeout, STOP set, or a
        line too long or not an object."""
        end = time.monotonic() + timeout
        while b"\n" not in self.buf:
            if len(self.buf) > LINE_MAX:
                return None
            left = end - time.monotonic()
            if left <= 0 or (stop is not None and stop()):
                return None
            r, _, _ = select.select([self.conn], [], [], min(left, 1.0))
            if not r:
                continue
            try:
                chunk = self.conn.recv(4096)
            except OSError:
                return None
            if not chunk:
                return None
            self.buf += chunk
        line, self.buf = self.buf.split(b"\n", 1)
        if len(line) > LINE_MAX:
            return None
        try:
            v = json.loads(line.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None
        return v if isinstance(v, dict) else None


def _closed(conn):
    """True when the peer closed CONN (a read would answer EOF)."""
    try:
        r, _, _ = select.select([conn], [], [], 0)
        if not r:
            return False
        return conn.recv(1, socket.MSG_PEEK) == b""
    except OSError:
        return True


class Scheduler(object):
    """The Core behind the host's socket. PEER_FLEET(pid) -> (fleet id, its
    config dir) or None: the front's own pid, or a live child floor's."""

    def __init__(self, peer_fleet, state=None, mins=None, fast=None, long=None, clock=time.monotonic,
                 push_disk=None, min_free=None, log=None):
        self.state = state
        self.peer_fleet = peer_fleet
        self.clock = clock
        self.log = log or _log
        if fast is None or long is None:
            hf, hl = host_slots()
            fast = hf if fast is None else fast
            long = hl if long is None else long
        self.push_disk, self.min_free = push_disk, min_free
        self.core = Core(mins or {}, fast=fast, long=long, probe=self._probe, disk_ok=self._disk_ok, log=self.log)
        self.cv = threading.Condition()
        self.conns = 0
        self.lock_fd = None
        self.sock = None
        self.closing = False

    def _probe(self, slot):
        return probe_slot(slot_path(slot, self.state))

    def _disk_ok(self, counted, scratches=()):
        """One more push fits: the free disk, less what the COUNTED pushes
        under way may still write (I-11: what one has written is already out
        of the free disk), less PUSH_DISK for the new one, leaves MIN_FREE."""
        if not self.push_disk:
            return True
        try:
            free = shutil.disk_usage(os.path.dirname(sched_dir(self.state))).free
        except OSError:
            return False
        owe = unwritten(self.push_disk, scratches, counted)
        ok = free - owe - self.push_disk >= (self.min_free or 0)
        if not ok:
            self.log("push: disk short of a push: %d MiB free, %d push(es) under way may write %d MiB more,"
                     " a push needs %d MiB" % (free >> 20, counted, owe >> 20, self.push_disk >> 20))
        return ok

    def _status(self, now):
        """Write the status lines (pushes/.sched/status) when they change, or
        every STATUS_EVERY_S: what `status` on the host's command line shows."""
        text = "\n".join(status_lines(self.core.stats(now))) + "\n"
        if text == getattr(self, "_said", None) and now - getattr(self, "_said_at", -INF) < STATUS_EVERY_S:
            return
        path = os.path.join(sched_dir(self.state), "status")
        try:
            with open(path + ".tmp", "w", encoding="ascii", errors="replace") as f:
                f.write(text)
            os.replace(path + ".tmp", path)
        except OSError:
            return
        self._said, self._said_at = text, now

    def start(self):
        """Take the singleton lock, probe every slot, bind; False when another
        floor owns this host's scheduler."""
        d = sched_dir(self.state)
        os.makedirs(d, mode=0o700, exist_ok=True)
        os.makedirs(slots_dir(self.state), mode=0o700, exist_ok=True)
        fd = os.open(os.path.join(d, "lock"), os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            self.log("push: another floor owns this host's push scheduler; this floor's pushes are refused")
            return False
        self.lock_fd = fd
        with self.cv:
            for s in self.core.slots:
                if not self._probe(s):
                    self.core.orphans.add(s)
                    self.log("push: slot %s's lock is held at the scheduler's start: busy until let go" % s)
        path = sock_path(self.state)
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        sk = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sk.bind(path)
        os.chmod(path, 0o600)
        sk.listen(MAX_CONN)
        self.sock = sk
        threading.Thread(target=self._accept, daemon=True, name="pushsched-accept").start()
        threading.Thread(target=self._tick, daemon=True, name="pushsched-tick").start()
        self.log("push: the host's push scheduler is up: %d fast, %d long slot(s); guarantees %s" % (
            self.core.fast, self.core.long,
            ", ".join("%s=%d" % kv for kv in sorted(self.core.gp.items())) or "none"))
        return True

    def stop(self):
        self.closing = True
        try:
            if self.sock:
                self.sock.close()
        except OSError:
            pass
        with self.cv:
            self.cv.notify_all()

    def kick(self):
        """Grant what can be granted now; the caller holds cv."""
        self.core.assign(self.clock())
        self.cv.notify_all()

    def _tick(self):
        last = -INF
        while not self.closing:
            time.sleep(1)
            with self.cv:
                now = self.clock()
                if now - last >= PROBE_S or now < last:
                    self.core.reprobe(now)
                    last = now
                self.kick()
                self._status(now)

    def _accept(self):
        while not self.closing:
            try:
                conn, _ = self.sock.accept()
            except OSError as e:
                if self.closing:
                    return
                if e.errno in (errno.EMFILE, errno.ENFILE):
                    time.sleep(1)
                continue
            # The peer, read once at accept, never cached past this
            # connection (SO_PEERCRED: the connecting process's pid).
            try:
                pid = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                                                          struct.calcsize("3i")))[0]
            except OSError:
                conn.close()
                continue
            with self.cv:
                over = self.conns >= MAX_CONN
                if not over:
                    self.conns += 1
            if over:
                self._refuse_close(conn, "busy", "the host's push scheduler has every connection in use;"
                                                 " nothing was pushed; push again in a few minutes")
                continue
            threading.Thread(target=self._serve_counted, args=(conn, pid), daemon=True).start()

    def _refuse_close(self, conn, gate, reason):
        try:
            _send(conn, {"op": "refuse", "gate": gate, "reason": reason})
        except OSError:
            pass
        conn.close()

    def _serve_counted(self, conn, pid):
        try:
            self.serve(conn, pid)
        except Exception as e:                              # noqa: BLE001
            self.log("push: the scheduler's connection failed: %s" % type(e).__name__)
        finally:
            conn.close()
            with self.cv:
                self.conns -= 1

    def serve(self, conn, pid):
        peer = self.peer_fleet(pid)
        if not peer:
            self.log("push: a connection from pid %d, no floor this front started, refused" % pid)
            return _send(conn, {"op": "refuse", "gate": "host",
                                "reason": "this floor is not one the host's push scheduler started"
                                          " (another floor owns it?); nothing was pushed"})
        fleet, fdir = peer
        rd = LineReader(conn)
        msg = rd.readline(WANT_WAIT_S)
        if not msg or msg.get("op") != "want":
            return _send(conn, {"op": "refuse", "gate": "host", "reason": "the scheduler takes a want first"})
        box, wait_s, size, long = msg.get("box"), msg.get("wait_s"), msg.get("size"), msg.get("long", False)
        if not isinstance(box, str) or not box or len(box) > 64 or not box.replace("-", "").replace(".", "") \
                .replace("_", "").isalnum() or not box.isascii():
            return _send(conn, {"op": "refuse", "gate": "host", "reason": "not a box name"})
        if not isinstance(wait_s, int) or isinstance(wait_s, bool) or not 1 <= wait_s <= WAIT_MAX_S:
            return _send(conn, {"op": "refuse", "gate": "host", "reason": "wait_s is 1 to %d" % WAIT_MAX_S})
        if not isinstance(size, int) or isinstance(size, bool) or not 0 <= size <= SIZE_MAX or \
                not isinstance(long, bool):
            return _send(conn, {"op": "refuse", "gate": "host", "reason": "size is 0 to %d bytes; long is true or"
                                                                         " false" % SIZE_MAX})
        if box not in roster_roles(fdir):
            return _send(conn, {"op": "refuse", "gate": "host", "reason": "%s is not on fleet %s's roster" % (
                box, fleet)})
        with self.cv:
            known = fleet in self.core.mins
        fmin = None if known else fleet_min(fdir, self.core.fast)
        with self.cv:
            try:
                a = self.core.want(fleet, box, wait_s, self.clock(), size=size, long=long, fleet_min=fmin)
            except Refuse as e:
                return _send(conn, {"op": "refuse", "gate": e.gate, "reason": e.reason})
            self.kick()
        try:
            self._run(conn, rd, a)
        finally:
            with self.cv:
                if a.state in ("eligible", "granted"):
                    self.core.abandon(a, self.clock())
                    self.kick()

    def _run(self, conn, rd, a):
        while True:
            with self.cv:
                while a.state == "eligible" and not self.closing:
                    self.cv.wait(1)
                    if a.state == "eligible" and _closed(conn):
                        return
                if a.state == "refused":
                    return _send(conn, {"op": "refuse", "gate": a.gate, "reason": a.reason})
                if a.state != "granted":
                    return
                cap = RUN_FAST if a.lane == "F" else RUN_MAX
                grant = {"op": "grant", "lease": a.lease, "slot": a.slot, "lane": a.lane, "cap_s": cap,
                         "fast_s": FAST_S if a.lane == "F" else 0,
                         "fast_bytes": FAST_BYTES if a.lane == "F" else 0,
                         "slot_path": slot_path(a.slot, self.state)}
            _send(conn, grant)
            # The floor answers within the run's cap and its kill grace.
            end = time.monotonic() + cap + KILL_GRACE_S + 60
            while True:
                msg = rd.readline(max(0, end - time.monotonic()))
                if not msg or msg.get("op") != "scratch":
                    break
                path = msg.get("path")
                root = os.path.realpath(os.path.dirname(sched_dir(self.state)))
                if isinstance(path, str) and os.path.realpath(path).startswith(root + os.sep):
                    with self.cv:
                        self.core.scratch(a, os.path.realpath(path))
            with self.cv:
                now = self.clock()
                if not msg:
                    return
                if msg.get("op") == "orphan":
                    self.core.orphan_return(a, now)
                    self.log("push: %s/%s found slot %s's lock held; granted again elsewhere" % (
                        a.fleet, a.box, grant["slot"]))
                    self.kick()
                    continue
                if msg.get("op") != "done":
                    return
                try:
                    nxt = self.core.done(a, now, cut=msg.get("cut") is True, penalize=msg.get("penalize") is True)
                except Refuse as e:
                    self.kick()
                    return _send(conn, {"op": "refuse", "gate": e.gate, "reason": e.reason})
                self.kick()
                if nxt is None:
                    return _send(conn, {"op": "ok"})


def _log(text):
    from floor import bus
    bus._log(text)


_running = None


def start_host(children, home_fid, home_dir, state=None):
    """The front's scheduler: the fleets it knows now (each with the switch
    on and a member; any other joins on its first ask), the host's slots;
    the peers its own pid (the home fleet) and its live children. None when
    another floor owns it."""
    global _running
    from floor import hostpush
    from floor.fleets import list_fleets
    fast, long = host_slots()
    known = [(fid, d) for fid, d in list_fleets()]
    if home_fid and home_dir and all(fid != home_fid for fid, _ in known):
        known.append((home_fid, home_dir))
    mins = fleet_mins(known, fast)
    me = os.getpid()

    def peer(pid):
        if pid == me:
            return (home_fid, home_dir) if home_fid and home_dir else None
        return children.peer_of(pid) if children is not None else None

    s = Scheduler(peer, state=state, mins=mins, fast=fast, long=long,
                  push_disk=hostpush.PUSH_DISK, min_free=hostpush.MIN_FREE)
    if mins and sum(mins.values()) - min(mins.values()) > fast - 1:
        s.log("push: fleets ask for %d guaranteed fast slots, the host has %d: apportioned %s."
              " Raise HOST_PUSH_FAST or lower a FLEET_PUSH_FAST_MIN" % (
                  sum(mins.values()), fast, ", ".join("%s=%d" % kv for kv in sorted(s.core.gp.items()))))
    if not s.start():
        return None
    _running = s
    return s


# --------------------------------------------------------------------------
# the floor's side
# --------------------------------------------------------------------------

class Client(object):
    """One ask's connection to the host's scheduler."""

    def __init__(self, path=None, stop=None):
        self.path = path or sock_path()
        self.stop = stop
        self.conn = None
        self.rd = None

    def want(self, box, wait_s, size=0, long=False):
        conn = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        conn.settimeout(10)
        try:
            conn.connect(self.path)
        except OSError:
            conn.close()
            raise Refuse("host", "the host's push scheduler is not running; nothing was pushed; push again later")
        conn.settimeout(None)
        self.conn, self.rd = conn, LineReader(conn)
        try:
            _send(conn, {"op": "want", "box": box, "wait_s": int(max(1, min(WAIT_MAX_S, wait_s))),
                         "size": int(max(0, min(SIZE_MAX, size))), "long": bool(long)})
        except OSError:
            raise Refuse("host", "the host's push scheduler did not take the ask; nothing was pushed; push again")

    def grant(self, timeout):
        """The next grant (a dict), or Refuse."""
        msg = self.rd.readline(timeout, stop=self.stop)
        if msg is None:
            if self.stop is not None and self.stop():
                raise Refuse("host", "this box stopped answering the floor; nothing was pushed; ask again")
            raise Refuse("host", "the host's push scheduler went away (restarted?); nothing was pushed; push again")
        if msg.get("op") == "refuse":
            gate = msg.get("gate") if msg.get("gate") in ("busy", "share", "host", "wait", "long") else "host"
            raise Refuse(gate, str(msg.get("reason") or "refused by the host's push scheduler")[:600])
        if msg.get("op") != "grant" or not isinstance(msg.get("slot"), str):
            raise Refuse("host", "the host's push scheduler answered nothing a floor reads")
        return msg

    def done(self, cut=False, penalize=False):
        """Say the run is over. The last one waits (DONE_WAIT_S at most) for
        the scheduler's `ok`: the lease is closed before the box hears its
        answer, so its next push is never this one's duplicate."""
        try:
            _send(self.conn, {"op": "done", "cut": bool(cut), "penalize": bool(penalize)})
        except OSError:
            return
        if not cut:
            self.rd.readline(DONE_WAIT_S, stop=self.stop)

    def scratch(self, path):
        """Say the run's scratch (the disk check charges what it may still
        write, not what it wrote)."""
        try:
            _send(self.conn, {"op": "scratch", "path": path})
        except OSError:
            pass

    def orphan(self):
        try:
            _send(self.conn, {"op": "orphan"})
        except OSError:
            pass

    def close(self):
        if self.conn is not None:
            try:
                self.conn.close()
            except OSError:
                pass
            self.conn = None
