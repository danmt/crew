"""The host's one push scheduler (#1024 PR 3a): who pushes next, host-wide.

Every fleet's floor takes a member's push ask (floor/hostpush.py: the form,
the member's credential, its fork) and then asks THIS scheduler for a slot
before it touches the box's bundle. One scheduler runs per host, in the
front floor (the process that owns the port), behind a singleton lock; every
fleet's child floor reaches it over a unix socket under the host's state.

THE RULE (SC3, with a guaranteed fast slot per fleet, plan r3 §A.2, the
operator's ruling (ii) of 2026-12-15):

  Slots. FAST fast slots and LONG long slots (host.conf HOST_PUSH_FAST,
  HOST_PUSH_LONG; 3 and 1). A fast run may do FAST_S of host work before its
  push to GitHub begins (push-recv.sh writes $WORK/pushing), at most
  RUN_FAST in all; a run cut at FAST_S before `pushing`, or whose bundle is
  past FAST_BYTES, moves to the LONG lane inside the scheduler with a NEW
  `e` and no penalty, and marks its box MARK_S, so its next asks start long.
  A long run holds its slot at most RUN_MAX. Only builder and triage boxes
  (PUSH_ROLES) start fast; every other role's push is long only.

  Class. An ask is `under` when its box used its lane less than its share in
  the last WIN seconds (n x WIN / max(active boxes, n)), else `over`.

  The guarantee. FLEET_PUSH_FAST_MIN (fleet.conf, default 1) fast slots that
  a fleet's boxes can always get WHEN THEY ASK: a priority on the next freed
  slot, never a reservation, so an idle fleet holds no slot, disk or memory.
  When the minimums leave no slot shared for some fleet, FAST - 1 is
  apportioned (largest remainder, ties by fleet id): FAST - G_o >= 1 for
  every fleet (architect r3 C1). A fleet the scheduler did not know at its
  start has g' = 0 until the front restarts (C6).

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
  The long slot: under by age, then over by use.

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
  For a long ask: floor(K_L / LONG) x HOLD_LONG. HOLD_* is the slot's real
  hold: the run's cap, the kill grace of `timeout -k`, and the probe period
  (C2).

  Admission instead of a drop. An under ask whose dl + HOLD + MARGIN_S is
  past the box's own wait (the ask's wait_s, less what it already waited) is
  refused at once, `busy`, no strike: nothing was pushed. An over ask has no
  bound: it is refused `share` once it could no longer finish in its wait.
  Nothing an ask was admitted with is ever taken back; an under ask past its
  dl is logged "SC3 bound broken" and still granted in its turn, never
  refused. A slot left idle by disk short of a push or by an orphaned slot
  lock is an EXCEPTION to the bound (C3), logged as such.

THE SLOT LIVES WITH THE PUSH. A granted floor takes
<state>/pushes/.slots/<slot> (flock) and passes the fd to push-recv.sh,
which runs under `timeout -k KILL_GRACE_S`: the lock is held exactly as long
as the push runs, whatever happens to the floor. A slot is free only when no
lease holds it AND a LOCK_NB probe succeeds; one held with no lease is an
orphan, busy and counted against the disk, probed again every PROBE_S.

THE PROTOCOL: newline JSON, lines of at most LINE_MAX, one ask a connection.
  floor -> {"op": "want", "box": B, "wait_s": N}
  sched -> {"op": "grant", "lease", "slot", "lane", "cap_s", "fast_s", "fast_bytes"}
         | {"op": "refuse", "gate", "reason"}
  floor -> {"op": "done", "cut": bool, "penalize": bool}   (cut: move to long;
                                                            a second grant or
                                                            refuse follows)
         | {"op": "orphan"}                                 (the slot's lock
                                                            was held: granted
                                                            again elsewhere)
The fleet is the peer's, by SO_PEERCRED at accept: a live child floor the
front started, or the front itself; never a field. The box must be on that
fleet's roster, and its role (fast or long only) is the roster's.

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
FAST_BYTES = 64 * 1024 * 1024
MARK_S = 3600
MARGIN_S = 120
WAIT_MIN_S, WAIT_MAX_S = 60, 7200
# A grant within a second of its bound is on time: the scheduler reads a real
# clock between the event that frees a slot and the grant it makes (an ask
# admitted on an idle host has a bound of 0 and is granted a moment later).
CLOCK_SLACK_S = 1
# How long a floor waits for the scheduler's `ok` to its last `done`.
DONE_WAIT_S = 10
# What a box that names no wait (an older crew-push.sh) waits.
WAIT_DEFAULT_S = 1500
# The active cap the share's window is sized for (HOST_MAX_PUSHERS, PR 3a
# part 2): WIN = max(1800, RUN_FAST x C / FAST).
ACTIVE_CAP = 12
STRIKE_WINDOW_S = 3600
STRIKE_USAGE_S = 300
PUSH_ROLES = ("builder", "triage")
FAST_DEFAULT, LONG_DEFAULT, MIN_DEFAULT = 3, 1, 1
FAST_MAX, LONG_MAX = 16, 8
LINE_MAX = 1024
MAX_CONN = 64
WANT_WAIT_S = 10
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


class Ask(object):
    __slots__ = ("fleet", "box", "e", "seq", "lane", "cls", "dl", "wait_s", "t_in", "state", "slot", "lease",
                 "gate", "reason", "over_by", "exc", "granted_at")

    def __init__(self, fleet, box, wait_s, t_in):
        self.fleet, self.box, self.wait_s, self.t_in = fleet, box, wait_s, t_in
        self.e = self.seq = self.lane = self.cls = self.dl = self.slot = self.lease = None
        self.state, self.gate, self.reason, self.over_by, self.exc, self.granted_at = "new", "", "", None, False, None

    @property
    def key(self):
        return (self.e, self.seq)

    @property
    def who(self):
        return (self.fleet, self.box)


class Core(object):
    """The rule, with no threads and no I/O but the two it is handed: PROBE
    (slot -> its lock is free) and DISK_OK (pushes counted -> one more fits).
    Every method takes NOW; the caller holds the lock."""

    def __init__(self, mins=None, fast=FAST_DEFAULT, long=LONG_DEFAULT, cap=ACTIVE_CAP,
                 probe=None, disk_ok=None, log=None):
        self.fast, self.long = fast, long
        self.gp = apportion(mins or {}, fast)
        self.win = max(1800, RUN_FAST * cap // max(fast, 1))
        self.slots = dict([("F%d" % i, None) for i in range(fast)] + [("L%d" % i, None) for i in range(long)])
        self.freed_by = {}
        self.orphans = set()
        self.elig = {}
        self.runs = {}
        self.marks = {}
        self.strikes = {}
        self.alpha = {}
        self.seq = 0
        self.lease_n = 0
        self.probe = probe or (lambda slot: True)
        self.disk_ok = disk_ok or (lambda counted: True)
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

    def deadline(self, a):
        ahead = [x for x in self.elig.values() if x is not a and x.lane == a.lane and x.cls == "U" and x.key < a.key]
        if a.lane == "L":
            k = len(self.leases("L")) + len(ahead)
            return (k // self.long) * HOLD_LONG
        k = len(self.leases("F")) + len(ahead)
        kf = self.frun(a.fleet) + sum(1 for x in ahead if x.fleet == a.fleet)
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

    def want(self, fleet, box, wait_s, now, push_role=True):
        """An admitted Ask, or Refuse (busy at once: no strike)."""
        who = (fleet, box)
        if who in self.elig or any(a.who == who for a in self.leases()):
            raise Refuse("busy", "this box has a push with the host already; wait for its answer")
        a = Ask(fleet, box, wait_s, now)
        lane = "L" if (not push_role or self.marks.get(who, -INF) > now) else "F"
        return self._admit(a, lane, now, wait_s)

    def _admit(self, a, lane, now, wait_left):
        self.seq += 1
        a.e, a.seq, a.lane, a.state, a.exc = now, self.seq, lane, "eligible", False
        if lane == "F" and not self.active(a.fleet):
            self.alpha[a.fleet] = a.key
        n = self.fast if lane == "F" else self.long
        boxes = set(self.elig) | {x.who for x in self.leases()} | {w for w in self.runs if self.used(w, now) > 0}
        act = len(boxes | {a.who})
        share = n * self.win / max(act, n)
        a.cls = "U" if self.used(a.who, now) < share else "O"
        self.elig[a.who] = a
        hold = HOLD_FAST if lane == "F" else HOLD_LONG
        if a.cls == "U":
            a.dl = self.deadline(a)
            if a.dl + hold + MARGIN_S > wait_left:
                del self.elig[a.who]
                a.state = "refused"
                k = len(self.leases(lane)) + sum(1 for x in self.elig.values()
                                                  if x.lane == lane and x.cls == "U" and x.key < a.key)
                kf = sum(1 for x in self.leases(lane) if x.fleet == a.fleet) + sum(
                    1 for x in self.elig.values() if x.lane == lane and x.fleet == a.fleet and x.cls == "U"
                    and x.key < a.key)
                go = self.guarantee(a.fleet, a.key)[0]
                self.log("push: admission refused %s/%s lane %s (K %d, K_f %d, G_o %d, dl %s, wait %ds)" % (
                    a.fleet, a.box, lane, k, kf, go, "none" if a.dl == INF else "%ds" % a.dl, wait_left))
                self.refused.append((now, a.fleet, a.box, lane))
                if lane == "F":
                    raise Refuse("busy", "%d pushes are ahead of yours (%d in your fleet); nothing was pushed;"
                                         " push again in a few minutes" % (k, kf))
                raise Refuse("busy", "a large push cannot start in time under this load; nothing was pushed:"
                                     " split it, or push later")
        else:
            a.dl = None
            a.over_by = now + wait_left - hold - MARGIN_S
        return a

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
        """Grant every slot that can be granted; refuse over asks past their
        time. [(ask, "grant"|"refuse")]."""
        out = []
        for a in list(self.elig.values()):
            if a.cls == "O" and now > a.over_by:
                del self.elig[a.who]
                a.state, a.gate = "refused", "share"
                a.reason = ("this box pushed more than its share lately and its push could not start in time;"
                            " nothing was pushed; push again later")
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
                disk = self.disk_ok(counted)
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
                         " lock, or the disk short of a push): an exception to the bound, not a break" % (
                             a.fleet, a.box, waited, a.dl))
            else:
                self.breaks += 1
                self.log("push: SC3 bound broken: %s/%s waited %ds, bound %ds" % (a.fleet, a.box, waited, a.dl))
        self.lease_n += 1
        a.state, a.slot, a.lease, a.granted_at = "granted", s, self.lease_n, now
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
        a.slot = None

    def done(self, a, now, cut=False, penalize=False):
        """A granted run ended. CUT: before its push began (or its bundle too
        big for the fast lane): moved to long with a new e, its box marked,
        no penalty; the moved Ask, or Refuse. Else None."""
        lane = a.lane
        self._close(a, now)
        a.state = "done"
        if cut and lane == "F":
            self.marks[a.who] = now + MARK_S
            return self._admit(a, "L", now, a.wait_s - (now - a.t_in))
        if penalize:
            self.strikes.setdefault(a.who, []).append(now)
        return None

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
        a.slot, a.lease, a.state = None, None, "eligible"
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
                "guarantees": [{"fleet": f, "apportioned": g, "running": self.frun(f), "active": self.active(f)}
                               for f, g in sorted(self.gp.items())],
                "orphans": sorted(self.orphans), "breaks": self.breaks, "exceptions": self.exceptions}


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


def fleet_mins(fleets, fast):
    """{fleet: FLEET_PUSH_FAST_MIN} over FLEETS [(id, dir)] with the switch
    on and a push-role member on the roster."""
    from floor import ghread
    out = {}
    for fid, d in fleets:
        if not fid or ghread._conf_value("HOST_MIRROR", d) != "1":
            continue
        if not any(r in PUSH_ROLES for r in roster_roles(d).values()):
            continue
        out[fid] = _int_in(ghread._conf_value("FLEET_PUSH_FAST_MIN", d) or str(MIN_DEFAULT), 0, fast, MIN_DEFAULT)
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

    def __init__(self, peer_fleet, state=None, mins=None, fast=None, long=None, clock=time.time,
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

    def _disk_ok(self, counted):
        if not self.push_disk:
            return True
        try:
            free = shutil.disk_usage(os.path.dirname(sched_dir(self.state))).free
        except OSError:
            return False
        ok = free - (counted + 1) * self.push_disk >= (self.min_free or 0)
        if not ok:
            self.log("push: disk short of a push: %d MiB free, %d push(es) counted at %d MiB each" % (
                free >> 20, counted, self.push_disk >> 20))
        return ok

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
        last = 0
        while not self.closing:
            time.sleep(1)
            with self.cv:
                now = self.clock()
                if now - last >= PROBE_S or now < last:
                    self.core.reprobe(now)
                    last = now
                self.kick()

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
        box, wait_s = msg.get("box"), msg.get("wait_s")
        if not isinstance(box, str) or not box or len(box) > 64 or not box.replace("-", "").replace(".", "") \
                .replace("_", "").isalnum() or not box.isascii():
            return _send(conn, {"op": "refuse", "gate": "host", "reason": "not a box name"})
        if not isinstance(wait_s, int) or isinstance(wait_s, bool) or not 1 <= wait_s <= WAIT_MAX_S:
            return _send(conn, {"op": "refuse", "gate": "host", "reason": "wait_s is 1 to %d" % WAIT_MAX_S})
        role = roster_roles(fdir).get(box)
        if role is None:
            return _send(conn, {"op": "refuse", "gate": "host", "reason": "%s is not on fleet %s's roster" % (
                box, fleet)})
        with self.cv:
            try:
                a = self.core.want(fleet, box, wait_s, self.clock(), push_role=role in PUSH_ROLES)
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
            msg = rd.readline(cap + KILL_GRACE_S + 60)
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
    on and a push-role member), the host's slots; the peers its own pid (the
    home fleet) and its live children. None when another floor owns it."""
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

    def want(self, box, wait_s):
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
            _send(conn, {"op": "want", "box": box, "wait_s": int(max(1, min(WAIT_MAX_S, wait_s)))})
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
            gate = msg.get("gate") if msg.get("gate") in ("busy", "share", "host") else "host"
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
