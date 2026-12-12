"""The telemetry snapshot both tiers publish into."""

import os
import threading
import time
from datetime import datetime, timezone

from floor.alerts import ReachabilityAlerts
from floor.ping import (PING_FAILS_TO_WEDGE, PING_INTERVAL_S,
                        PING_STALE_AFTER_S, PING_TIMEOUT_S, PROBE_TIMEOUT_S,
                        log, ping_box)
from floor import CREW_ROOT
from floor import store as fleet_store
from floor.roster import (CONFIG_DIR, FLOOR_VERSION, agent_conf_path, box_states,
                          read_roster, role_conf_path)
from floor.units import (apply_role, build_unit, droid_behaviour, droid_hp, fmt_dur,
                         stuck_verdict, unit_defaults)
from floor.fleets import fleet_id_of
from floor.boxentry import entry_mode, shell_hint


def wedged(ping, now):
    """Has this box stopped answering RIGHT NOW? One definition (#486).

    `get()` below paints UNREACHABLE on exactly this condition, restart's
    force-then-start recovery escalates on it, and `get()` SERVES the answer
    as `ping.wedged` so the page spells no threshold of its own. Two
    spellings of one rule would let the page and the control disagree about
    which boxes are wedged — and the operator would meet that disagreement
    mid-incident, which is the one moment the console has to be believable.

    The page had exactly that bug: `PING_FAILS_SHOWN=3` against a
    `CREW_FLOOR_PING_FAILS` an operator may set to anything. At this repo's
    own test threshold of 2 the collector force-stopped a box the confirm
    dialog still described as a graceful restart. A published classification
    is the fix rather than a published threshold: the rule can grow a term —
    staleness already is one — without every reader having to grow it too.

    A STALE ping is not wedged. The tier has not run recently enough for
    either answer to be a claim about now, and "unmeasured" must not become a
    reason to kill a guest: the cost of being wrong here is a lost session,
    against a graceful restart that merely times out.
    """
    if not ping:
        return False
    if int(now - ping["ts"]) > PING_STALE_AFTER_S:
        return False
    return not ping["ok"] and ping["fails"] >= PING_FAILS_TO_WEDGE


# --------------------------------------------------------------------------
# poller
# --------------------------------------------------------------------------

def stale_for_down(ping, unit, states_at):
    """A heartbeat taken before the poll that saw this box stopped or absent:
    it describes a box that is no longer up, and is neither served nor
    decided on (#763 round 9/10)."""
    note = unit.get("note", "") or ""
    return ping["ts"] < states_at and (note.startswith("stopped") or note.startswith("not created"))


class Fleet:
    """The telemetry snapshot, refreshed by one background thread."""

    def __init__(self, interval, alert_command=""):
        self.interval = interval
        self.lock = threading.Lock()
        self.snapshot = {"live": True, "generated": None, "version": FLOOR_VERSION,
                         "units": [], "polling": True}
        self._confs = {}
        self._operator_confs = {}
        # A poll is N concurrent `box exec` calls across the whole fleet. Every
        # control action wants a refresh afterwards, so without single-flight a
        # burst of clicks becomes a burst of full-fleet probe storms — and if
        # one box is wedged, each of those storms lasts the full timeout.
        self._poll_lock = threading.Lock()   # one poll at a time, ever
        self._flag_lock = threading.Lock()
        self._refreshing = False             # a refresh chain is running
        self._pending = False                # ...and another was asked for
        # The ping tier keeps its OWN lock. Sharing _poll_lock would queue
        # every ping behind a 45s evidence probe, so the fast signal would run
        # at the slow tier's cadence — precisely the coupling it exists to
        # break. The two tiers touch no shared mutable state but self.pings.
        self._ping_lock = threading.Lock()
        self.pings = {}                      # box -> {ok, ms, ts, fails, err}
        self._last_fails = {}                # previous round, for transition logging
        self.alerts = ReachabilityAlerts(alert_command, PING_FAILS_TO_WEDGE)
        # Called with a box's name when a ping round finds it answering and
        # the round before did not (it was stopped, asleep or wedged): the
        # outbox bus drains a woken box first (#984).
        self.on_box_up = []
        # ...and with a box's name when it answered the round before and does
        # not now, or is gone (stopped, removed): #1024's reads drop its asks.
        self.on_box_down = []
        self._last_ok = {}

    def agent_conf(self, agent):
        if agent not in self._confs:
            try:
                with open(agent_conf_path(agent)) as f:
                    self._confs[agent] = f.read()
            except OSError:
                self._confs[agent] = ""
        return self._confs[agent]

    def operator_conf(self, agent, roles):
        """Configuration stream for an operator-launched model session.

        Keep the box-side shell as the one parser: the host only layers the
        same files `load_conf` would source, in precedence order.
        """
        key = (agent, roles)
        if key in self._operator_confs:
            return self._operator_confs[key]

        paths = [(os.path.join(CREW_ROOT, "shared", "conf", "fleet.defaults.conf"), None),
                 (os.path.join(CONFIG_DIR, "fleet.conf"), None),
                 (agent_conf_path(agent), None)]
        # fleet.roster stores a box's roles comma-joined in one column while
        # load_conf sources every role profile in that declared order.
        for role in (item.strip() for item in roles.split(",")):
            if role:
                paths.append((role_conf_path(role), role))
        chunks = []
        for path, role in paths:
            try:
                with open(path) as src:
                    data = src.read()
                    chunks.append(data if data.endswith("\n") else data + "\n")
            except OSError as exc:
                if role is not None:
                    log("operator session: role profile %s was not resolved: %s" %
                        (path, exc))
        self._operator_confs[key] = "".join(chunks)
        return self._operator_confs[key]

    def box_unreachable(self, name):
        """The control plane's read of the fast tier (#486 D3).

        Kept here rather than in actions.py because the ping map is this
        object's, and reading it without `_ping_lock` would race a round that
        is replacing it wholesale. A box with no published ping — never
        pinged, stopped, or skipped because `box list` failed — is not
        unreachable; it is unmeasured, and `wedged` ranks those apart.
        """
        with self._ping_lock:
            p = self.pings.get(name)
        with self.lock:
            snap = self.snapshot
        unit = next((u for u in snap.get("units", []) if u.get("box") == name), None)
        # ONE FACT: the heartbeat the page is served is the one this decides
        # on. A box the last poll saw stopped drops an older heartbeat from the
        # page (`get`), so it is dropped here too — otherwise the page offers a
        # graceful restart while this answers force, and the restart is
        # refused as a mismatch nobody can see (#763 round 10, ci-floor).
        if p is not None and unit is not None and stale_for_down(p, unit, snap.get("states_at") or 0):
            p = None
        return wedged(p, time.time())

    def request_refresh(self):
        """Refresh after a control action, coalescing a burst into one poll.

        At most one poll runs and at most one more is queued: an operator who
        clicks five things gets the fleet re-read once after the last of them,
        not five overlapping fleet-wide probe storms.
        """
        def chain():
            while True:
                try:
                    self.poll_once()
                except Exception as e:                  # noqa: BLE001
                    log("refresh failed: %s" % e)
                with self._flag_lock:
                    if not self._pending:
                        self._refreshing = False
                        return
                    self._pending = False

        with self._flag_lock:
            if self._refreshing:
                self._pending = True
                return
            self._refreshing = True
        threading.Thread(target=chain, daemon=True).start()

    def poll_once(self):
        # Serialised against every other poll: the periodic loop and a
        # post-action refresh must never probe the fleet at the same time.
        with self._poll_lock:
            return self._poll_once_locked()

    def _poll_once_locked(self):
        roster = read_roster()
        # strict, because since #204 absence HIDES a console: an empty dict has
        # always been ambiguous between "this host has no boxes" and "the
        # question could not be asked", and the poller is now a caller that
        # acts on absence. The ping tier already reads it this way; see
        # box_states' docstring for the argument.
        states, states_ok = box_states(strict=True)
        now = time.time()

        units = [None] * len(roster)
        threads = []

        def work(i, unit):
            try:
                # The store rides every poll (#758): a probe that answers is
                # ingested after it is parsed, one that does not records a
                # failed pull, and a box that cannot be asked is served from
                # what the host already holds. Each thread opens its own
                # connection inside the store; nothing here is shared.
                units[i] = build_unit(unit, states.get(unit["box"]),
                                      self.agent_conf(unit["agent"]), now,
                                      inventory_ok=states_ok, store=fleet_store)
            except Exception as e:                          # noqa: BLE001
                u = dict(unit)
                u.update(unit_defaults())
                u["note"] = "probe error: %s" % e
                units[i] = u

        # Boxes are probed concurrently: serially, seven `box exec` round-trips
        # would make the poll interval a function of fleet size.
        for i, unit in enumerate(roster):
            t = threading.Thread(target=work, args=(i, unit), daemon=True)
            t.start()
            threads.append(t)
        for t in threads:
            t.join(PROBE_TIMEOUT_S + 15)
        fid = fleet_id_of(CONFIG_DIR) or "default"
        for u in units:
            if u:
                u["shell"] = shell_hint(u["box"], u.get("agent"))
                # The world's additions (#932, doc 09 §4.7): the role decided
                # here, from the roster line and the fleet kind, never from
                # the vendor; and the behaviour and health it reads.
                apply_role(u, fid)
        # The health panel's history (#899): each member's status, landed only
        # where it changed. A store that cannot take it costs the poll nothing.
        try:
            fleet_store.record_statuses({u["box"]: u.get("status", "offline") for u in units if u}, now)
        except Exception as e:                              # noqa: BLE001
            log("health: statuses not recorded: %s" % e)

        snap = {
            "live": True,
            "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "version": FLOOR_VERSION,
            "interval": self.interval,
            "ping_interval": PING_INTERVAL_S,
            "units": [u for u in units if u],
            # The door into a box (#792), and per unit the `box shell` line an
            # operator pastes — `--user <agent>` on box 0.11.0 and later.
            "box_entry": entry_mode() or "unknown",
            "polling": True,
            # When the inventory was read (#763 round 9): a box this poll saw
            # stopped or absent drops a heartbeat older than that reading — the
            # ping map is replaced once a round, so a box stopped mid-round
            # kept its last answer for up to a ping interval.
            "states_at": now,
        }
        with self.lock:
            self.snapshot = snap
        self.alerts.observe_floor_events(snap["units"])
        return snap

    # --- the ping tier -----------------------------------------------------

    def ping_once(self):
        """One `box exec -- true` per running roster box, concurrently.

        Boxes that are stopped or absent are skipped, not pinged: `box exec`
        into a stopped box fails for a reason the operator already knows, and
        counting that as a wedge would make every deliberately-down box red.

        Returns None when the round could not be run at all.
        """
        states, states_ok = box_states(strict=True)
        if not states_ok:
            # `box list` failed, so every state reads None, every box looks
            # absent, and the roster empties. Publishing that would issue zero
            # pings AND reset every consecutive-miss counter — a transient
            # hiccup on the host silently switching off the tier that detects
            # boxes not answering, and clearing the evidence it had gathered.
            # Skip the round instead: the previous pings stay published and
            # keep ageing, which is visible, rather than vanishing, which is
            # not.
            return None
        roster = [u for u in read_roster()
                  if states.get(u["box"]) not in (None, "stopped")]
        now = time.time()
        results = {}
        # Read the previous round ONCE, under the lock, instead of each thread
        # reaching into self.pings while another round may be replacing it.
        with self._ping_lock:
            prev_round = dict(self.pings)

        def work(name):
            ok, ms, err, facts = ping_box(name)
            prev = prev_round.get(name) or {}
            results[name] = {
                "ok": ok, "ms": ms, "ts": now, "err": err,
                "lockheld": facts.get("lockheld"), "uptime": facts.get("uptime"),
                # Consecutive misses, not a rate: one dropped ping is noise,
                # a run of them is a wedge. Reset on any success.
                "fails": 0 if ok else int(prev.get("fails", 0)) + 1,
                # Kept across the whole failed run so both alert edges can say
                # how long the box was unreachable without estimating from a
                # poll count whose cadence stretches under a wedged guest.
                "down_since": (None if ok else
                               (prev.get("down_since")
                                if prev.get("down_since") is not None else now)),
            }

        threads = [threading.Thread(target=work, args=(u["box"],), daemon=True)
                   for u in roster]
        for t in threads:
            t.start()
        for t in threads:
            t.join(PING_TIMEOUT_S + 5)

        with self._ping_lock:
            # A COPY. join() with a timeout returns whether or not the thread
            # finished and these are daemons, so a ping still blocked inside
            # communicate() (which run()'s docstring warns can outlive its
            # deadline against a wedged box) will eventually execute
            # `results[name] = ...`. Publishing `results` itself would let that
            # late writer mutate the live snapshot outside this lock and set
            # fails back to 0 from a stale `prev` — masking the very wedge that
            # made it late. It lands on an orphan instead.
            published = dict(results)
            # Replace wholesale rather than update(): a box that left the
            # roster (or went down) must lose its stale ping, not keep the
            # last one it ever answered forever.
            self.pings = published
        return published

    def ping_loop(self):
        while True:
            t0 = time.time()
            try:
                res = self.ping_once()
                if res is None:
                    log("ping: skipped a round — `box list` failed; "
                        "previous heartbeats left in place")
                    time.sleep(max(2, PING_INTERVAL_S - (time.time() - t0)))
                    continue
                # Only log transitions. At a 10s cadence a line per round is
                # 8,640 lines a day of "everything is fine", which is how an
                # operator learns to stop reading the log.
                for name, p in sorted(res.items()):
                    if not p["ok"] and p["fails"] == PING_FAILS_TO_WEDGE:
                        log("ping: %s stopped answering (%s)" % (name, p["err"]))
                    elif p["ok"] and (self._last_fails.get(name, 0)
                                      >= PING_FAILS_TO_WEDGE):
                        log("ping: %s is answering again (%dms)" % (name, p["ms"]))
                self._last_fails = {n: p["fails"] for n, p in res.items()}
                self.notify_up(res)
                with self.lock:
                    units = list(self.snapshot.get("units", []))
                self.alerts.observe(res, read_roster(), units)
            except Exception as e:                          # noqa: BLE001
                log("ping round failed: %s" % e)
            time.sleep(max(2, PING_INTERVAL_S - (time.time() - t0)))

    def notify_up(self, res):
        """Run on_box_up for each box answering now that did not last round."""
        for name, p in sorted(res.items()):
            if p["ok"] and not self._last_ok.get(name):
                for hook in self.on_box_up:
                    try:
                        hook(name)
                    except Exception as e:                  # noqa: BLE001
                        log("ping: a box-up hook failed for %s: %s" % (name, e))
        for name in sorted(n for n, ok in self._last_ok.items() if ok and not res.get(n, {}).get("ok")):
            for hook in self.on_box_down:
                try:
                    hook(name)
                except Exception as e:                      # noqa: BLE001
                    log("ping: a box-down hook failed for %s: %s" % (name, e))
        self._last_ok = {n: bool(p["ok"]) for n, p in res.items()}

    def get(self):
        """The evidence snapshot, with the fresher ping tier laid over it.

        The overlay happens at read time, not at poll time: pings land every
        ~10s and the evidence snapshot is rebuilt every ~60s, so merging at
        poll time would serve ping data up to a minute stale — which is the
        whole thing this tier exists to avoid.
        """
        with self.lock:
            snap = self.snapshot
        with self._ping_lock:
            pings = self.pings
        if not pings:
            return snap

        now = time.time()
        units = []
        states_at = snap.get("states_at") or 0
        for u in snap.get("units", []):
            p = pings.get(u["box"])
            if p is not None and stale_for_down(p, u, states_at):
                p = None
            if p is None:
                units.append(u)
                continue
            u = dict(u)
            age = int(now - p["ts"])
            # `stale` is a THIRD answer, never folded into ok/not-ok: the tier
            # has not run recently enough for either to be a claim about now.
            stale = age > PING_STALE_AFTER_S
            # SERVED, not merely used server-side. These drove the STUCK
            # escalation while never reaching the wire, so the drill this PR
            # adds read ping.uptime / ping.lockheld and got None on every real
            # host — an assertion that could only fail, for a reason nobody
            # would trace to a missing dict key. Publishing them also makes the
            # fast tier's own reading visible to an operator.
            # `wedged` is the DECISION, not the ingredients. `fails` and
            # `stale` are served beside it because an operator reading the
            # payload deserves the evidence, but no reader is expected to
            # recombine them: the page that tried had `>= 3` hard-coded
            # against a threshold this repo's own suite sets to 2, so the
            # confirm dialog promised a graceful restart while the collector
            # force-stopped the guest. One rule, decided here (#486).
            u["ping"] = {"ok": p["ok"], "ms": p["ms"], "age": age,
                         "fails": p["fails"], "stale": stale,
                         "wedged": wedged(p, now),
                         "lockheld": p.get("lockheld"), "uptime": p.get("uptime")}
            # The passenger: a lock age read on the ping's own 10s clock,
            # rather than waiting up to 60s for the next evidence poll. This
            # is the wedge the SILENT rule cannot see — cron ticking, duty.log
            # fresh, nothing moving — and it was the slowest thing on the
            # console to notice.
            #
            # Only ever ESCALATES. A ping that read nothing (no lock file, an
            # unparseable line, a guest where $HOME is not what we assumed)
            # leaves whatever the evidence poll concluded untouched: the
            # passenger may report a wedge sooner, never clear one, and never
            # contradict the tier that reads the file properly.
            #
            # The AGE is the ping's and the CEILING is the evidence tier's,
            # and that split is deliberate. Only the evidence poll reads
            # duty.log, so only it knows which session is in flight and what
            # ceiling that session declared; the ping reads one number out of
            # one file. So the fast tier contributes the fresher age and
            # borrows `u["cur"]` for what to measure it against — up to 60s
            # old, and a lane's ceiling does not change inside a session.
            # `stuck_verdict` is units.py's, called and never re-derived: this
            # site used to compare `held > STUCK_AFTER_S` itself and spell its
            # own copy of the sentence, which is exactly how the badge and the
            # note come to disagree (#610).
            held = p.get("lockheld")
            if not stale and p["ok"]:
                lock, stuck_note = stuck_verdict(held, u.get("cur"))
                if lock["stuck"] and not u["lock"]["stuck"]:
                    u["lock"] = lock
                    u["state"] = "working"
                    # Composed when a credential is already broken: both are
                    # true, they need different fixes, and replacing the note
                    # would hide which login to redo.
                    u["note"] = ("%s · %s" % (stuck_note, u["note"])
                                 if u["authfail"] and u["note"] else stuck_note)
            if stale:
                # Say so rather than rendering an old green as current. Not
                # `offline`: an unmeasurable box is not a dead one, and
                # claiming otherwise is the same overreach in the other
                # direction.
                u["note"] = u["note"] or (
                    "heartbeat has not run for %s — the collector cannot reach "
                    "`box list`" % fmt_dur(age))
                _rejudge(u)
                units.append(u)
                continue
            # A box that has missed PING_FAILS_TO_WEDGE pings in a row is
            # unreachable NOW, whatever the last evidence probe concluded up
            # to a minute ago. This overrides "working" on purpose: a session
            # that was running when we last looked cannot be progressing
            # inside a guest that no longer answers an exec.
            if wedged(p, now):
                u["state"] = "offline"
                # PREPENDED to whatever the evidence poll concluded, never
                # substituted for it. A wedged box's probe note is
                # "unreachable: timed out after 45s", which says WHY far better
                # than a ping count can — and replacing it made the wedged
                # box's reason depend on whether the ping tier had accumulated
                # enough misses yet, so the same fleet described itself two
                # different ways depending on timing.
                ping_note = "UNREACHABLE — %d pings unanswered (%s)" % (
                    p["fails"], p["err"])
                u["note"] = ("%s · %s" % (ping_note, u["note"])
                             if u["note"] else ping_note)
            _rejudge(u)
            units.append(u)
        return dict(snap, units=units)

    def loop(self):
        while True:
            t0 = time.time()
            try:
                snap = self.poll_once()
                # SILENT is an alarm, so a box somebody deliberately stopped
                # does not spend one — the same rule the note ordering applies,
                # in the one number an operator reads without opening the page.
                # Counted separately rather than dropped: "3 units, 0 silent"
                # on a fleet that is entirely disarmed would be true and
                # useless.
                off = [u for u in snap["units"] if u["state"] == "offline"]
                stopped = sum(1 for u in off if u["paused"] or u["disarmed"])
                log("polled %d units (%d silent, %d paused/disarmed) in %.1fs"
                    % (len(snap["units"]), len(off) - stopped, stopped,
                       time.time() - t0))
            except Exception as e:                          # noqa: BLE001
                log("poll failed: %s" % e)
            time.sleep(max(5, self.interval - (time.time() - t0)))


def _rejudge(u):
    """The ping overlay changed what the unit says: its droid's behaviour and
    health follow it (#932), decided by the same functions as at poll time."""
    if "role_error" in u:
        u["behaviour"], u["plate"] = droid_behaviour(u)
        u["hp"] = droid_hp(u)
