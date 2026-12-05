"""The floor runs the CLI's verbs (#815): one job at a time on the host.

A job is ONE invocation of the CLI, as a host process, for the fleet this
process serves: `up` (the whole roster), `create` (`up <box>`, one member),
`hire`, `upgrade` and `down`. The floor adds no flow of its own: the verb does
what it does on the command line, and the page shows it running.

Three rules carry the whole design:

  ONE AT A TIME, HOST-WIDE. The slot is a lock file under the host state
  directory, taken non-blocking by the request that starts a job and held by
  the job until its process exits. Every floor process on the host — the one
  serving `/`, and each fleet's child behind `/f/<id>/` — takes the same file,
  so a second job anywhere on the host is refused, naming the one running. The
  record of the running job sits beside the lock, so any tab on any fleet can
  show what the host is doing.

  NEVER BESIDE THE SCHEDULE. A job also takes the host maintenance lock the
  scheduled verbs take (`restart`, `reset`, `tick`), so the cron never starts
  or stops a box mid-`up`, and a floor job is refused while a scheduled run
  holds it.

  THE PLAN FIRST. `up` and `create` run only after a `--dry-run` of the same
  verb has been shown: the run names the plan job it confirms, and is refused
  unless that plan succeeded, is recent, is this fleet's, and the roster has not
  changed since it was read.

The child process never inherits a lock: `subprocess` closes every descriptor
but the three standard ones (close_fds), so no orphan can outlive the job
holding the slot (the #809 shape).
"""

import fcntl
import json
import os
import re
import subprocess
import threading
import time
import uuid

from floor import CREW_ROOT
from floor.ping import log
from floor.roster import CONFIG_DIR, read_roster, roster_etag

CREW_CLI = os.environ.get("CREW_FLOOR_CREW_CLI") or os.path.join(CREW_ROOT, "cli", "crew")
PLAN_FRESH_S = int(os.environ.get("CREW_FLOOR_PLAN_FRESH_S", "900"))
OUTPUT_LINES = 4000
RECENT = 20

RESIZE_SIZES = ("s", "m", "l", "xl", "default")
RE_CPU = re.compile(r"^[1-9][0-9]{0,3}$")
RE_AMOUNT = re.compile(r"^[1-9][0-9]{0,6}(MiB|GiB|TiB)$")


def _resize_argv(box, body):
    """`crew resize <box>` with what the page chose (#922). A preset or
    `default`, and/or any of cpu, memory and disk; `restart` asks for the
    graceful restart that applies it to a running box. Raises ValueError,
    answered 400, for anything the CLI would refuse as a usage error."""
    argv = ["resize", box]
    size = str(body.get("size", "") or "").strip()
    if size:
        if size not in RESIZE_SIZES:
            raise ValueError("size is one of %s, not %r" % (", ".join(RESIZE_SIZES), size))
        argv += ["--size", size]
    for key, rx, what in (("cpu", RE_CPU, "a whole number of CPUs"),
                          ("memory", RE_AMOUNT, "an amount like 12GiB"),
                          ("disk", RE_AMOUNT, "an amount like 80GiB")):
        v = str(body.get(key, "") or "").strip()
        if v:
            if not rx.match(v):
                raise ValueError("%s is %s, not %r" % (key, what, v))
            argv += ["--" + key, v]
    if len(argv) == 2:
        raise ValueError("name a size: a preset, or cpu, memory or disk")
    if body.get("restart"):
        argv.append("--restart")
    return argv


# verb -> (needs a box, needs a confirmed plan, argv builder, takes the host
# maintenance lock). resize leaves the lock to the CLI, which takes it around
# its own apply and its restart: held here, it would refuse its own restart.
VERBS = {
    "up":      (False, True,  lambda box, body: ["up"], True),
    "create":  (True,  True,  lambda box, body: ["up", box], True),
    "hire":    (True,  False, lambda box, body: ["hire", box], True),
    "upgrade": (True,  False, lambda box, body: ["upgrade", box], True),
    "down":    (False, False, lambda box, body: ["down"], True),
    "resize":  (True,  True,  _resize_argv, False),
}


def host_state_dir():
    explicit = os.environ.get("CREW_HOST_STATE_DIR")
    if explicit:
        return explicit
    # On a service host, the service's own state dir — the CLI's default (#822).
    from floor.fleets import data_dir, service_conf_value
    if service_conf_value("CREW_SERVICE_USER") is not None:
        return os.path.join(data_dir(), "state")
    xdg = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(xdg, "crew")


def _paths():
    d = host_state_dir()
    return (d, os.path.join(d, ".floor-job.lock"), os.path.join(d, "floor-job.json"),
            os.path.join(d, ".host-maintenance.lock"))


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write_json(path, obj):
    tmp = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f)
    os.replace(tmp, path)


def _maintenance_holder(lock_path):
    raw = ""
    try:
        with open(lock_path + ".holder", encoding="utf-8") as f:
            raw = f.read().split()
    except OSError:
        raw = []
    if len(raw) >= 2 and raw[0].isdigit():
        age = max(0, int(time.time()) - int(raw[0]))
        return "'crew %s' (running %ds, pid %s)" % (raw[1], age, raw[2] if len(raw) > 2 else "?")
    return "another host maintenance job of the CLI"


def describe(rec):
    if not rec:
        return "another job"
    what = "crew %s" % " ".join(rec.get("argv") or [rec.get("verb", "?")])
    return "%s on fleet %s (running %ds)" % (what, rec.get("fleet", "?"),
                                             max(0, int(time.time() - rec.get("started", time.time()))))


def take_slot(verb, take_maint):
    """The host's one-job slot, and with `take_maint` the host maintenance
    lock beside it: (slot, maint, None), or (None, None, (status, body)) — the
    refusal naming what holds them. Shared by every job runner (#815, #932)."""
    state_dir, slot_path, rec_path, maint_path = _paths()
    try:
        os.makedirs(state_dir, exist_ok=True)
        slot = open(slot_path, "a")
    except OSError as e:
        return None, None, (500, {"ok": False, "error": "cannot open the floor's job slot at %s: %s"
                                                        % (slot_path, e)})
    try:
        fcntl.flock(slot, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        slot.close()
        running = _read_json(rec_path)
        return None, None, (409, {"ok": False, "busy": True,
                                  "error": "one job at a time on this host: %s is running" % describe(running),
                                  "running": running})
    maint = None
    if take_maint:
        try:
            maint = open(maint_path, "a")
            fcntl.flock(maint, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            if maint:
                maint.close()
            slot.close()
            return None, None, (409, {"ok": False, "busy": True,
                                      "error": "the host maintenance lock is held by %s; no job was started"
                                               % _maintenance_holder(maint_path)})
        try:
            with open(maint_path + ".holder", "w", encoding="utf-8") as f:
                f.write("%d floor:%s %d\n" % (int(time.time()), verb, os.getpid()))
        except OSError:
            pass
    return slot, maint, None


class Jobs:
    """This fleet's jobs: the one running (host-wide), and its recent ones."""

    def __init__(self, fleet_id):
        self.fleet_id = fleet_id
        self.lock = threading.Lock()
        self.jobs = {}          # id -> job dict (this process's jobs only)
        self.order = []
        self.journal = os.path.join(CONFIG_DIR, ".jobs-journal.log")
        self.logdir = os.path.join(CONFIG_DIR, "store", "jobs")

    # -- reading ------------------------------------------------------------
    def _public(self, j, lines=None):
        out = {k: j[k] for k in ("id", "fleet", "verb", "box", "plan", "argv", "state",
                                 "rc", "started", "ended", "actor", "confirms", "step")}
        out["elapsed"] = int((j["ended"] or time.time()) - j["started"])
        out["lines"] = len(j["output"])
        out["output"] = j["output"][-lines:] if lines else j["output"]
        return out

    def get(self, job_id):
        with self.lock:
            j = self.jobs.get(job_id)
            return self._public(j) if j else None

    def snapshot(self):
        """What any tab asks every second while something runs: the HOST's
        running job (from the shared record, whichever fleet started it) and
        this fleet's recent jobs with their output tails."""
        _, _, rec_path, _ = _paths()
        rec = _read_json(rec_path)
        current = None
        if rec and rec.get("state") == "running":
            # A record whose process is gone was left by a floor that died
            # mid-job; the lock it held died with it, so it is not running.
            pid = rec.get("floor_pid")
            alive = True
            if isinstance(pid, int):
                try:
                    os.kill(pid, 0)
                except OSError:
                    alive = False
            if alive:
                current = {k: rec.get(k) for k in ("id", "fleet", "verb", "box", "plan",
                                                   "argv", "started", "step", "actor")}
                current["elapsed"] = int(time.time() - rec.get("started", time.time()))
                # The world page's names for the same facts (#932): the line
                # the job last printed, and that it runs.
                current["last"] = rec.get("step") or ""
                current["running"] = True
        with self.lock:
            recent = [self._public(self.jobs[i], lines=200) for i in self.order[-RECENT:]][::-1]
        return {"fleet": self.fleet_id, "current": current, "recent": recent,
                "verbs": sorted(VERBS)}

    # -- starting -----------------------------------------------------------
    def start(self, body, actor=""):
        verb = str(body.get("verb", "") or "")
        box = str(body.get("box", "") or "").strip()
        plan = bool(body.get("plan"))
        confirms = str(body.get("confirm", "") or "")
        if verb not in VERBS:
            return 400, {"ok": False, "error": "unknown verb %r (one of: %s)" % (verb, ", ".join(sorted(VERBS)))}
        needs_box, needs_plan, argv_of, takes_maint = VERBS[verb]
        if needs_box:
            if box not in {u["box"] for u in read_roster()}:
                return 400, {"ok": False, "error": "%r is not a member of this fleet's roster" % box}
        else:
            box = ""
        if plan and not needs_plan:
            return 400, {"ok": False, "error": "%s has no plan to show; it runs when confirmed" % verb}
        try:
            argv = argv_of(box, body)
        except ValueError as e:
            return 400, {"ok": False, "error": str(e)}
        if plan:
            argv = argv + ["--dry-run"]
        elif needs_plan:
            err = self._check_plan(confirms, verb, box, argv)
            if err:
                return 409, {"ok": False, "error": err}

        slot, maint, refusal = take_slot(verb, take_maint=not plan and takes_maint)
        if refusal:
            return refusal

        job = self._new_job(verb, box, plan, argv, actor, confirms, [argv])
        job["etag"] = roster_etag()
        return self._launch(job, slot, maint)

    def _new_job(self, verb, box, plan, argv, actor, confirms, steps):
        return {"id": uuid.uuid4().hex[:12], "fleet": self.fleet_id, "verb": verb, "box": box,
                "plan": plan, "argv": argv, "state": "running", "rc": None,
                "started": time.time(), "ended": None, "actor": actor, "confirms": confirms,
                "step": "starting crew %s" % " ".join(steps[0] if steps and isinstance(steps[0], list) else argv),
                "output": [], "steps": steps, "etag": ""}

    def _launch(self, job, slot, maint):
        with self.lock:
            self.jobs[job["id"]] = job
            self.order.append(job["id"])
            if len(self.order) > 200:
                old = self.order.pop(0)
                self.jobs.pop(old, None)
        self._record(job)
        threading.Thread(target=self._run, args=(job, slot, maint), daemon=True).start()
        return 202, {"ok": True, "job": self._public(job)}

    def _check_plan(self, plan_id, verb, box, argv=None):
        if not plan_id:
            return ("%s runs only after its plan has been shown: run the plan first "
                    "(the dry run), then confirm that plan" % verb)
        with self.lock:
            p = self.jobs.get(plan_id)
            p = dict(p) if p else None
        if not p or not p["plan"]:
            return "plan %s is not a plan this floor showed — run the plan again" % plan_id
        if p["verb"] != verb or p["box"] != box:
            return "plan %s was for %s %s, not %s %s — run the plan again" % (
                plan_id, p["verb"], p["box"] or "(fleet)", verb, box or "(fleet)")
        # The plan shown is the run confirmed: a resize planned at one size is
        # not a confirmation of another (#922).
        if argv is not None and p["argv"][:-1] != argv:
            return "plan %s showed crew %s, not crew %s — run the plan again" % (
                plan_id, " ".join(p["argv"][:-1]), " ".join(argv))
        if p["state"] != "done" or p["rc"] != 0:
            return "plan %s did not succeed (state %s, exit %s) — nothing to confirm" % (plan_id, p["state"], p["rc"])
        if time.time() - (p["ended"] or 0) > PLAN_FRESH_S:
            return "plan %s is older than %ds — run the plan again so it reads the host as it is" % (plan_id, PLAN_FRESH_S)
        if p["etag"] != roster_etag():
            return "the roster changed since plan %s was read — run the plan again" % plan_id
        return ""

    # -- running ------------------------------------------------------------
    def _record(self, job):
        _, _, rec_path, _ = _paths()
        rec = {k: job[k] for k in ("id", "fleet", "verb", "box", "plan", "argv", "state",
                                   "rc", "started", "ended", "actor", "step")}
        rec["floor_pid"] = os.getpid()
        try:
            _write_json(rec_path, rec)
        except OSError as e:
            log("jobs: cannot write the job record %s: %s" % (rec_path, e))

    def _env(self, job):
        env = dict(os.environ)
        env["CREW_CONFIG_DIR"] = CONFIG_DIR
        env.pop("CREW_FLEET", None)
        env["CREW_FLEET_WALK"] = "1"      # a job is one fleet's, never a host walk
        env["CREW_FLOOR_JOB_ID"] = job["id"]
        return env

    def _out(self, job, logf, line):
        with self.lock:
            job["output"].append(line)
            if len(job["output"]) > OUTPUT_LINES:
                del job["output"][:len(job["output"]) - OUTPUT_LINES]
            if line.strip():
                job["step"] = line.strip()[:200]
        if logf:
            logf.write(line + "\n")
            logf.flush()

    def _run(self, job, slot, maint):
        env = self._env(job)
        log_path = None
        logf = None
        try:
            os.makedirs(self.logdir, exist_ok=True)
            log_path = os.path.join(self.logdir, "%s-%s.log" % (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(job["started"])), job["id"]))
            logf = open(log_path, "w", encoding="utf-8")
        except OSError:
            logf = None
        rc = None
        try:
            steps = job.get("steps") or [job["argv"]]
            rc = 0
            for n, step in enumerate(steps):
                if isinstance(step, dict):
                    # A step the floor writes itself (a host plan's listing):
                    # lines, no process.
                    for line in step.get("text") or []:
                        self._out(job, logf, line)
                    continue
                if len(steps) > 1:
                    self._out(job, logf, "== [%d/%d] crew %s" % (n + 1, len(steps), " ".join(step)))
                rc = self._run_step(job, step, env, logf)
                if rc != 0:
                    if len(steps) > 1 and n + 1 < len(steps):
                        self._out(job, logf, "== stopped: crew %s exited %s; %d step(s) not run"
                                  % (" ".join(step), rc, len(steps) - n - 1))
                    break
        except OSError as e:
            with self.lock:
                job["output"].append("the floor could not run crew: %s" % e)
            rc = 127
        finally:
            # The record and the journal are written from the FINAL state while
            # this job still holds the slot and the maintenance lock, and only
            # after both are released does the job read finished (#847). The
            # other order let a client that saw "done" start the next job inside
            # the window where the slot was still held, and get a 409.
            final = dict(job)
            final["rc"] = rc
            final["ended"] = time.time()
            final["state"] = "done" if rc == 0 else "failed"
            final["step"] = ("finished: exit %s" % rc)
            if logf:
                logf.close()
            self._record(final)
            self._journal(final, log_path)
            if maint:
                try:
                    with open(maint.name + ".holder", "w", encoding="utf-8"):
                        pass
                except OSError:
                    pass
                maint.close()
            slot.close()
            with self.lock:
                for k in ("rc", "ended", "state", "step"):
                    job[k] = final[k]

    def _run_step(self, job, argv, env, logf):
        proc = subprocess.Popen([CREW_CLI] + argv, env=env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                close_fds=True, start_new_session=True,
                                text=True, errors="replace", bufsize=1)
        last_rec = 0.0
        for line in proc.stdout:
            self._out(job, logf, line.rstrip("\n"))
            if time.time() - last_rec > 1:
                self._record(job)
                last_rec = time.time()
        return proc.wait()

    def _journal(self, job, log_path):
        line = "%s %s fleet=%s verb=%s%s%s argv=%s rc=%s dur=%ds log=%s\n" % (
            time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(job["ended"])),
            job["actor"] or "-", self.fleet_id, job["verb"],
            (" box=%s" % job["box"]) if job["box"] else "",
            " plan=yes" if job["plan"] else (" confirms=%s" % job["confirms"] if job["confirms"] else ""),
            json.dumps(" ".join(job["argv"])), job["rc"],
            int(job["ended"] - job["started"]), log_path or "-")
        try:
            with open(self.journal, "a", encoding="utf-8") as f:
                f.write(line)
        except OSError as e:
            log("jobs: cannot append to %s: %s" % (self.journal, e))


# --------------------------------------------------------------------------
# The host's jobs (#932): the verbs that are no one fleet's. `up-all` and
# `down-all` run each fleet's own verb in turn as ONE job behind ONE plan;
# `chair-init` makes a host chair. They take the same host-wide slot as every
# fleet's job, so a host job and a fleet job never run side by side, and they
# are answered by the front alone (a fleet's child answers its one fleet).
# --------------------------------------------------------------------------

CHAIRS = ("planner", "sentinel", "mechanic")
HOST_VERBS = ("chair-init", "down-all", "up-all")
RE_REPO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+$")
RE_LOGIN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}$")


def host_fleets(include_chairs=True):
    """[(id, dir)] in the order a host-wide verb walks them: the chairs in
    build order (planner, sentinel, mechanic), then every project fleet."""
    from floor.fleets import list_fleets
    fl = list_fleets()
    chairs = [(c, d) for c in CHAIRS for fid, d in fl if fid == c]
    projects = [(fid, d) for fid, d in fl if fid not in CHAIRS]
    return (chairs if include_chairs else []) + projects


def _signature(fleets):
    """What a host plan read: every fleet it walked and its roster, as on disk."""
    return [[fid, roster_etag(os.path.join(d, "fleet.roster"))] for fid, d in fleets]


class HostJobs(Jobs):
    """The front's host-level jobs (#932). Journalled and logged under the
    host state directory, beside the slot they share."""

    def __init__(self):
        self.fleet_id = "host"
        self.lock = threading.Lock()
        self.jobs = {}
        self.order = []
        d = host_state_dir()
        self.journal = os.path.join(d, ".host-jobs-journal.log")
        self.logdir = os.path.join(d, "jobs")

    def _env(self, job):
        env = dict(os.environ)
        # A host job names its fleet on every step (`--fleet <id>`), or is a
        # chair's own verb: no fleet is inherited from the floor process.
        for k in ("CREW_CONFIG_DIR", "CREW_FLEET", "CREW_FLOOR_ROSTER", "CREW_FLOOR_STORE"):
            env.pop(k, None)
        env["CREW_FLEET_WALK"] = "1"
        env["CREW_FLOOR_JOB_ID"] = job["id"]
        return env

    def snapshot(self):
        snap = Jobs.snapshot(self)
        snap["verbs"] = list(HOST_VERBS)
        return snap

    def start(self, body, actor=""):
        verb = str(body.get("verb", "") or "")
        if verb not in HOST_VERBS:
            return 400, {"ok": False, "error": "unknown host verb %r (one of: %s)" % (verb, ", ".join(HOST_VERBS))}
        plan = bool(body.get("plan"))
        confirms = str(body.get("confirm", "") or "")
        if verb == "chair-init":
            if plan:
                return 400, {"ok": False, "error": "chair-init has no plan to show; it runs when confirmed"}
            try:
                argv = self._chair_argv(body)
            except ValueError as e:
                return 400, {"ok": False, "error": str(e)}
            steps, box, sig = [argv], argv[0], []
        else:
            include = body.get("include_chairs", True) is not False
            fleets = host_fleets(include)
            if not fleets:
                return 400, {"ok": False, "error": "no fleet on this host yet — nothing for %s to walk" % verb}
            sig = _signature(fleets)
            force = bool(body.get("force")) and verb == "down-all"
            if plan:
                steps = self._plan_steps(verb, fleets, force)
            else:
                err = self._check_host_plan(confirms, verb, sig, force)
                if err:
                    return 409, {"ok": False, "error": err}
                tail = ["up"] if verb == "up-all" else (["down", "--force"] if force else ["down"])
                steps = [["--fleet", fid] + tail for fid, _d in fleets]
            argv, box = [verb] + [fid for fid, _d in fleets], ""
        # chair-init writes a fleet and host.conf: under the maintenance lock,
        # like up and down. A plan reads only.
        slot, maint, refusal = take_slot(verb, take_maint=not plan)
        if refusal:
            return refusal
        job = self._new_job(verb, box, plan, argv, actor, confirms, steps)
        job["sig"] = sig
        job["force"] = bool(body.get("force")) and verb == "down-all"
        return self._launch(job, slot, maint)

    def _chair_argv(self, body):
        from floor.roster import profile_names
        from floor.fleets import fleets_dir, roster_names
        chair = str(body.get("chair", "") or "")
        if chair not in CHAIRS:
            raise ValueError("chair is one of %s, not %r" % (", ".join(CHAIRS), chair))
        if roster_names(os.path.join(fleets_dir(), chair)):
            raise ValueError("the %s already has its member — one per building" % chair)
        agent = str(body.get("agent", "") or "claude")
        if agent not in profile_names("agents"):
            raise ValueError("unknown agent %r (profiles: %s)" % (agent, ", ".join(profile_names("agents"))))
        size = str(body.get("size", "") or "s")
        if size not in ("s", "m", "l", "xl"):
            raise ValueError("size is s, m, l or xl, not %r" % size)
        argv = [chair, "init", "--agent", agent, "--size", size]
        name = str(body.get("name", "") or "")
        if name:
            from floor.roster import RE_BOX
            if not RE_BOX.match(name):
                raise ValueError("name %r is not a box name" % name)
            argv += ["--name", name]
        repo = str(body.get("repo", "") or "")
        if repo:
            if not RE_REPO.match(repo):
                raise ValueError("repo is owner/repo, not %r" % repo)
            argv += ["--repo", repo]
        login = str(body.get("login", "") or "")
        if login:
            if chair != "planner":
                raise ValueError("only the planner takes a login (TRUSTED_MINTERS)")
            if not RE_LOGIN.match(login):
                raise ValueError("login %r is not a GitHub login" % login)
            argv += ["--login", login]
        return argv

    def _plan_steps(self, verb, fleets, force):
        if verb == "up-all":
            return [["--fleet", fid, "up", "--dry-run"] for fid, _d in fleets]
        from floor.fleets import roster_names
        lines = ["crew down%s, fleet by fleet — every member's box is stopped:" % (" --force" if force else "")]
        for fid, d in fleets:
            names = roster_names(d)
            lines.append("  %s%s: %s" % (fid, " (chair)" if fid in CHAIRS else "",
                                         ", ".join(names) if names else "no member"))
        lines.append("Nothing is deleted; crew up (or Start all) brings them back.")
        return [{"text": lines}]

    def _check_host_plan(self, plan_id, verb, sig, force):
        if not plan_id:
            return ("%s runs only after its plan has been shown: run the plan first, then confirm it" % verb)
        with self.lock:
            p = self.jobs.get(plan_id)
            p = dict(p) if p else None
        if not p or not p["plan"]:
            return "plan %s is not a plan this floor showed — run the plan again" % plan_id
        if p["verb"] != verb:
            return "plan %s was for %s, not %s — run the plan again" % (plan_id, p["verb"], verb)
        if p["state"] != "done" or p["rc"] != 0:
            return "plan %s did not succeed (state %s, exit %s) — nothing to confirm" % (plan_id, p["state"], p["rc"])
        if time.time() - (p["ended"] or 0) > PLAN_FRESH_S:
            return "plan %s is older than %ds — run the plan again so it reads the host as it is" % (plan_id, PLAN_FRESH_S)
        if p.get("sig") != sig:
            return "the host's fleets or a roster changed since plan %s was read — run the plan again" % plan_id
        if bool(p.get("force")) != force:
            return "plan %s was %s --force — run the plan again" % (plan_id, "with" if p.get("force") else "without")
        return ""

    def run_now(self, verb, steps, actor="", box="", fleet=""):
        """Run STEPS as one host job and wait for it: the world's destructive
        verbs (discharge, demolish), which answer only once they are done.
        (status, job) — 409 with `busy` when the slot is taken. The CLI takes
        the maintenance lock itself (`crew box rm`, `crew fleet rm`)."""
        slot, maint, refusal = take_slot(verb, take_maint=False)
        if refusal:
            return refusal
        job = self._new_job(verb, box, False, [verb] + ([fleet] if fleet else []) + ([box] if box else []),
                            actor, "", steps)
        job["sig"] = []
        with self.lock:
            self.jobs[job["id"]] = job
            self.order.append(job["id"])
        self._record(job)
        self._run(job, slot, maint)
        return 200, self._public(job)
