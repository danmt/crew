"""Needs you (#943): one queue for everything that waits on the operator.

The foreman's data plane, built before the foreman (0.1.5 speaks it). Three
sources, merged newest first:

  planner   its proposals in the host store (#1042, floor/plans.py): every
            act of a class under `propose`, every escalation's routing, and
            any whose applying failed, each `P-<n>` with its class; and,
            while PLANNER_SERVICE_BOX is unset (the planner box, the
            default), its open proposals as before (issues labelled
            `proposal`, not `approved`, by number)
  mechanic  its remedies waiting for approval (labelled `remedied`, not
            `approved` or `done`), under propose and ring1 alike. One the
            host would not choose (two mechanics answered, #994) is labelled
            `ambiguous` and listed as such; approving it runs the newest
            answer. And the mechanic service when its host gave up waking it
            (`<mechanic fleet>/service/gave-up`): no mechanic answers until
            `crew mechanic service retry`.
  sentinel  the instruments' open findings that need a human, unless an
            operator dismissed that opening of it

Approve applies a planner proposal of the store (P-<n>) as the engine's App,
at once, and records how it went (a failed one stays, to be approved again or
rejected); it labels a planner box's proposal (a number) or a mechanic remedy
`approved` (the planner's next wake, or the host's next tick, carries it out).
Dismiss acknowledges a finding until it clears and opens again.
Reject (#932, Q7) is the real "no" for every source: a planner proposal of
the store is dismissed there, with the reason (a planner box's is labelled
`rejected`, commented and closed); a mechanic remedy is labelled
`rejected` and `done` (remedy_pass skips `done`), commented and closed; a
sentinel finding is acknowledged as Dismiss does. A fourth source, `world`,
is a stopped training queue (floor/world.py): Retry or Remove. A fifth, `ask`
(#1016, floor/ask.py), is a judgment role's open question with its options:
Answer, with an option or the operator's own words (`answer`). Asks sit
beside the approve/reject items; none of those becomes one. A sixth,
`parked` (#1013), is a claim a member has kept parked for more than
PARKED_DAYS: a park has no expiry, so the operator is asked instead — Unpark
or Cancel, the CLI's own verbs through /api/command.
Every read and write goes through the CLI or the engine's App, as the rest of
the floor does; nothing here decides anything.
"""

import calendar
import json
import os
import subprocess
import sys
import time

from floor import engine, plans, planner as host_planner
from floor.fleets import list_fleets
from floor.roster import CONFIG_DIR, CREW_ROOT

CLI = os.environ.get("CREW_FLOOR_CREW_CLI") or os.path.join(CREW_ROOT, "cli", "crew")


def _cli_json(args):
    env = dict(os.environ)
    if CONFIG_DIR:
        env["CREW_CONFIG_DIR"] = CONFIG_DIR
    try:
        p = subprocess.run(["bash", CLI] + args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, env=env, timeout=60, start_new_session=True)
        return json.loads(p.stdout.decode("utf-8", "replace") or "null")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def _chair_home(chair):
    from floor import fleetrepo
    for fid, d in list_fleets():
        if fid == chair:
            return fleetrepo.of(d)
    return None


def _state_dir():
    pol = _cli_json(["policy", "--json"]) or {}
    sd = pol.get("sched_dir") or ""
    return os.path.dirname(sd) if sd else ""


def _acks(state):
    try:
        with open(os.path.join(state, "sentinel", "acks.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def mechanic_items(issues, home):
    """Needs you's mechanic items from the home's open `remedied` issues:
    every one not `approved` or `done`. Nothing here reads the autonomy: an
    `ambiguous` one (#994) is listed under ring1 as under propose."""
    out = []
    for i in issues or []:
        names = [(l or {}).get("name") for l in i.get("labels") or [] if isinstance(l, dict)]
        if "approved" in names or "done" in names:
            continue
        amb = "ambiguous" in names
        out.append({"source": "mechanic", "kind": "ambiguous" if amb else "remedy", "ref": i["number"], "repo": home,
                    "title": ("two mechanics answered — approve to run the newest: " if amb else "") + (i.get("title") or ""),
                    "url": i.get("html_url") or "", "at": i.get("updated_at") or "", "actions": ["approve", "reject"]})
    return out


# A host chair run as a service (#994): what its give-up says it no longer
# answers, and the Needs you ref Dismiss retries it by. The mechanic's ref
# stays "service-gave-up", as it was.
SERVICE_ROLES = {"mechanic": ("diagnoses", "service-gave-up"),
                 "sentinel": ("findings", "sentinel-service-gave-up"),
                 "planner": ("its plans, requests and escalations", "planner-service-gave-up")}


def service_gave_up(mdir, role="mechanic"):
    """A role service's give-up (#994), as a Needs you item, or None.
    Short of a give-up, a service that can answer nothing (service/blocked),
    one on with no unit on record (service/no-unit, #1040), a wake stopped at
    its deadline (a wedged box, service/timed-out), one killed for memory
    (service/oom-killed) or one cut off before it ended (service/interrupted,
    #1040) is the item, in that order: Dismiss retries it the same way."""
    try:
        with open(os.path.join(mdir, "service", "gave-up"), encoding="utf-8") as f:
            words = f.read().split()
    except OSError:
        return (service_blocked(mdir, role) or service_no_unit(mdir, role) or service_timed_out(mdir, role)
                or service_oom_killed(mdir, role) or service_interrupted(mdir, role))
    n = words[0] if words and words[0].isdigit() else "?"
    at = words[1] if len(words) > 1 else ""
    what, ref = SERVICE_ROLES[role]
    return {"source": role, "kind": "service", "ref": ref, "repo": "",
            "title": "the %s service gave up after %s failed wakes in a row — no %s answers %s; "
                     "Dismiss tries again (crew %s service retry; its output: service/last-wake.log)"
                     % (role, n, role, what, role),
            "url": "", "at": at, "actions": ["dismiss"]}


def service_blocked(mdir, role="mechanic"):
    """A role service that can answer nothing at all (service/blocked, the
    host's: the sentinel with no engine App to post as), as a Needs you
    item, or None. Its wakes are not what failed, and are not counted. Only
    while the service is on (its switch in MDIR's fleet.conf): switched off,
    nothing of it waits on a person."""
    from floor import services
    if not services.conf_value(services.SWITCH.get(role, ""), mdir):
        return None
    try:
        with open(os.path.join(mdir, "service", "blocked"), encoding="utf-8") as f:
            at, _sp, why = f.read().strip().partition(" ")
    except OSError:
        return None
    return {"source": role, "kind": "service", "ref": SERVICE_ROLES[role][1], "repo": "",
            "title": "%s service: %s" % (role, why.strip() or "blocked"),
            "url": "", "at": at, "actions": ["dismiss"]}


def service_timed_out(mdir, role="mechanic"):
    """A role service's last wake stopped at the host's deadline (rolesvc.sh
    SVC_WAKE_MAX_S), as a Needs you item, or None."""
    try:
        with open(os.path.join(mdir, "service", "timed-out"), encoding="utf-8") as f:
            words = f.read().split()
    except OSError:
        return None
    at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(words[0]))) if words and words[0].isdigit() else ""
    max_s = words[1] if len(words) > 1 and words[1].isdigit() else "?"
    box = words[2] if len(words) > 2 else "its box"
    return {"source": role, "kind": "service", "ref": SERVICE_ROLES[role][1], "repo": "",
            "title": "a %s service wake ran past its deadline (%ss) in %s and was stopped — its box may be "
                     "wedged; counted as a failed wake. Dismiss tries again (crew %s service retry; its "
                     "output: service/last-wake.log)" % (role, max_s, box, role),
            "url": "", "at": at, "actions": ["dismiss"]}


def service_oom_killed(mdir, role="mechanic"):
    """A role service's last wake killed for memory (#1040: its unit's
    MemoryMax, systemd's Result=oom-kill; rolesvc.sh svc_settle), as a Needs
    you item, or None."""
    try:
        with open(os.path.join(mdir, "service", "oom-killed"), encoding="utf-8") as f:
            words = f.read().split()
    except OSError:
        return None
    at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(words[0]))) if words and words[0].isdigit() else ""
    limit = words[1] if len(words) > 1 else "?"
    box = words[2] if len(words) > 2 else "its box"
    return {"source": role, "kind": "service", "ref": SERVICE_ROLES[role][1], "repo": "",
            "title": "a %s service wake was killed for memory (MemoryMax=%s) in %s — counted as a failed wake; "
                     "%s_SVC_MEMORY_MAX (crew config) raises the limit. Dismiss tries again (crew %s service "
                     "retry; its output: service/last-wake.log)" % (role, limit, box, role.upper(), role),
            "url": "", "at": at, "actions": ["dismiss"]}


def service_no_unit(mdir, role="mechanic"):
    """A role service that is on but has no unit on record (#1040: a host set
    up before it; service/no-unit, written by each such tick), as a Needs you
    item, or None. Its box answers meanwhile; the fix is a re-run of init.
    Only while the service is on (its switch in MDIR's fleet.conf)."""
    from floor import services
    if not services.conf_value(services.SWITCH.get(role, ""), mdir):
        return None
    try:
        with open(os.path.join(mdir, "service", "no-unit"), encoding="utf-8") as f:
            words = f.read().split()
    except OSError:
        return None
    at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(words[0]))) if words and words[0].isdigit() else ""
    box = words[1] if len(words) > 1 else "its box"
    return {"source": role, "kind": "service", "ref": SERVICE_ROLES[role][1], "repo": "",
            "title": "the %s service in %s is on but has no systemd unit yet (set up before #1040) — it is not "
                     "woken, and the %s box answers meanwhile; run: crew %s init --service"
                     % (role, box, role, role),
            "url": "", "at": at, "actions": ["dismiss"]}


def service_interrupted(mdir, role="mechanic"):
    """A role service's last wake cut off before it ended on its own (#1040:
    no record of its end, a box that restarted or was stopped;
    service/interrupted, rolesvc.sh svc_settle), as a Needs you item, or None."""
    try:
        with open(os.path.join(mdir, "service", "interrupted"), encoding="utf-8") as f:
            at_s, _sp, rest = f.read().strip().partition(" ")
    except OSError:
        return None
    box, _sp, why = rest.partition(" ")
    at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(at_s))) if at_s.isdigit() else ""
    return {"source": role, "kind": "service", "ref": SERVICE_ROLES[role][1], "repo": "",
            "title": "a %s service wake was cut off in %s: %s — counted as a failed wake. Dismiss tries again "
                     "(crew %s service retry; its output: service/last-wake.log)"
                     % (role, box or "its box", why.strip() or "it never ended on its own", role),
            "url": "", "at": at, "actions": ["dismiss"]}


def retry_service(actor, role="mechanic"):
    """Dismissing the give-up: `crew <role> service retry`, the next tick wakes it."""
    try:
        p = subprocess.run(["bash", CLI, role, "service", "retry"], stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60, start_new_session=True)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 500, {"ok": False, "error": "crew %s service retry: %s" % (role, e)}
    out = p.stdout.decode("utf-8", "replace").strip()
    if p.returncode != 0:
        return 500, {"ok": False, "error": out or "crew %s service retry failed" % role}
    return 200, {"ok": True, "message": out, "by": actor}


PARKED_DAYS = 3


def order_max_fails(config_dir):
    """TASK_ORDER_MAX_FAILS as the CLI's tick reads it (fleet.defaults.conf,
    the fleet's fleet.conf over it; intent.order_max_fails)."""
    from floor import intent as member_intent
    return member_intent.order_max_fails(config_dir)


def parked_items(now=None, fleets=None):
    """Needs you's parked claims (#1013): each claim a member has kept parked
    longer than PARKED_DAYS, read from every fleet's
    `store/tasks/<box>.parked` (`<repo>#<n> <ts> <actor>`, written by the CLI,
    shared/lib/host/tasks.sh). Nothing expires a park: it stays reserved to
    its member, and is named here until the operator unparks or cancels it."""
    now = time.time() if now is None else now
    out = []
    for fid, d in (list_fleets() if fleets is None else fleets):
        tdir = os.path.join(d, "store", "tasks")
        try:
            names = sorted(os.listdir(tdir))
        except OSError:
            continue
        for fn in names:
            if not fn.endswith(".parked"):
                continue
            box = fn[:-len(".parked")]
            try:
                with open(os.path.join(tdir, fn), encoding="utf-8") as f:
                    lines = f.read().splitlines()
            except OSError:
                continue
            for line in lines:
                w = line.split()
                if len(w) < 2 or "#" not in w[0]:
                    continue
                ref, ts = w[0], w[1]
                try:
                    at = calendar.timegm(time.strptime(ts, "%Y-%m-%dT%H:%M:%SZ"))
                except ValueError:
                    continue
                days = int((now - at) // 86400)
                if now - at <= PARKED_DAYS * 86400:
                    continue
                repo, num = ref.rsplit("#", 1)
                out.append({"source": "parked", "kind": "parked", "ref": "%s:%s" % (box, ref), "repo": repo,
                            "fleet": fid, "box": box, "claim": ref,
                            "title": "%s has kept %s parked for %d days — unpark it (crew unpark %s %s) "
                                     "or hand it back (crew cancel %s %s)" % (box, ref, days, box, ref, box, ref),
                            "url": "https://github.com/%s/issues/%s" % (repo, num), "at": ts,
                            "actions": ["unpark", "cancel"]})
    return out


def order_items(fleets=None):
    """Needs you's stuck task orders (#1013): a park or cancel whose finish has
    failed TASK_ORDER_MAX_FAILS (3) times — `store/tasks/<box>.order` with its
    `<box>.fails` count, written by the CLI. The member works on meanwhile;
    the operator decides: look at it, or withdraw it with --abort. And a
    member whose orders could not be staged for as many ticks
    (`<box>.unstaged`): held, stopped once idle, until they are."""
    out = []
    for fid, d in (list_fleets() if fleets is None else fleets):
        tdir = os.path.join(d, "store", "tasks")
        cap = order_max_fails(d)
        try:
            names = sorted(os.listdir(tdir))
        except OSError:
            continue
        for fn in names:
            if fn.endswith(".unstaged"):
                box = fn[:-len(".unstaged")]
                try:
                    with open(os.path.join(tdir, fn), encoding="utf-8") as f:
                        ticks = int((f.readline() or "0").strip() or 0)
                    at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(os.path.getmtime(os.path.join(tdir, fn))))
                except (OSError, ValueError):
                    continue
                if ticks >= cap:
                    out.append({"source": "order", "kind": "unstaged", "ref": "%s:unstaged" % box, "repo": "",
                                "fleet": fid, "box": box, "claim": "",
                                "title": "%s's task orders could not be staged for %d ticks — it is held (stopped once "
                                         "idle); its tick log says why; crew start %s tries again" % (box, ticks, box),
                                "url": "", "at": at, "actions": []})
                continue
            if fn.endswith(".unboard"):
                # An unpark whose board half (its comment, then `set-aside`
                # off) has failed as often: the unpark stands, the label not.
                box = fn[:-len(".unboard")]
                try:
                    with open(os.path.join(tdir, fn), encoding="utf-8") as f:
                        lines = [ln.split() for ln in f.read().splitlines()]
                except OSError:
                    continue
                for w in lines:
                    if len(w) < 4 or "#" not in w[0] or not w[3].isdigit() or int(w[3]) < cap:
                        continue
                    repo, num = w[0].rsplit("#", 1)
                    out.append({"source": "order", "kind": "unpark-board", "ref": "%s:unpark:%s" % (box, w[0]),
                                "repo": repo, "fleet": fid, "box": box, "claim": w[0],
                                "title": "the unpark of %s on %s has not reached the board after %s tries (its "
                                         "comment, then the set-aside label off) — the unpark stands; its tick "
                                         "log says why. It is tried again on each tick while %s runs, and when it next starts "
                                         "(crew start %s)" % (w[0], box, w[3], box, box),
                                "url": "https://github.com/%s/issues/%s" % (repo, num), "at": w[1], "actions": []})
                continue
            if not fn.endswith(".order"):
                continue
            box = fn[:-len(".order")]
            try:
                with open(os.path.join(tdir, fn), encoding="utf-8") as f:
                    w = (f.readline() or "").split()
                with open(os.path.join(tdir, box + ".fails"), encoding="utf-8") as f:
                    fails = int((f.readline() or "0").strip() or 0)
            except (OSError, ValueError):
                continue
            if len(w) < 3 or w[0] not in ("park", "cancel") or "#" not in w[1] or fails < cap:
                continue
            verb, ref, ts = w[0], w[1], w[2]
            repo, num = ref.rsplit("#", 1)
            out.append({"source": "order", "kind": "order", "ref": "%s:%s" % (box, ref), "repo": repo,
                        "fleet": fid, "box": box, "claim": ref,
                        "title": "the %s of %s on %s has failed %d times — its log says why; it is retried "
                                 "each tick, or withdraw it (crew %s %s --abort)" % (verb, ref, box, fails, verb, box),
                        "url": "https://github.com/%s/issues/%s" % (repo, num), "at": ts,
                        "actions": []})
    return out


def planner_service_on():
    """The planner runs as a service (#1042): PLANNER_SERVICE_BOX is set in
    the planner chair fleet's fleet.conf. Unset, the planner box files its
    `proposal` issues in its home as before, and Needs you lists them."""
    from floor import services
    d, _home, _member = host_planner.where()
    return bool(d) and bool(services.conf_value("PLANNER_SERVICE_BOX", d))


def _store_ref(ref):
    """A planner ref the store answers (P-<n>); a number is the box planner's issue."""
    return isinstance(ref, str) and ref.strip().upper().startswith("P-")


def snapshot():
    items, errors, notes = [], [], []
    try:
        items.extend(plans.needs_items())
        # The escalations the planner left as is, with its why: no card (it
        # asks nothing), but never silent (#1042).
        notes = plans.left_as_is()
    except (Exception, SystemExit) as e:                    # noqa: BLE001
        # SystemExit: the planner's store newer than this crew (store.connect).
        errors.append("planner: %s: %s" % (type(e).__name__, e))
    if not planner_service_on():
        # The planner box (the switch unset, the default): its open proposals,
        # issues in its home, each by its number.
        pl = host_planner.snapshot()
        for p in pl.get("proposals") or []:
            items.append({"source": "planner", "kind": "proposal", "ref": p["number"], "repo": pl.get("home"),
                          "title": p["title"], "url": p["url"], "at": p["updated"], "actions": ["approve", "reject"]})
        if pl.get("error"):
            errors.append("planner: " + pl["error"])
    home = _chair_home("mechanic")
    if home:
        try:
            tok = engine.token_for(home.split("/", 1)[0])
            st, js = engine._request("GET", "/repos/%s/issues?labels=remedied&state=open&per_page=30" % home, bearer=tok)
            if st == 200 and isinstance(js, list):
                items.extend(mechanic_items(js, home))
            else:
                errors.append("mechanic: %s's remedies unreadable (%s)" % (home, st))
        except engine.EngineError as e:
            errors.append("mechanic: %s" % e)
    for fid, d in list_fleets():
        if fid in SERVICE_ROLES:
            g = service_gave_up(d, fid)
            if g:
                items.append(g)
    state = _state_dir()
    acks = _acks(state) if state else {}
    for f in _cli_json(["sentinel", "--json"]) or []:
        if not f.get("needs_human") or acks.get(f["id"]) == f.get("since"):
            continue
        items.append({"source": "sentinel", "kind": f.get("severity", "warn"), "ref": f["id"],
                      "title": f.get("what", f["id"]), "url": "", "at": f.get("since", ""),
                      "actions": ["dismiss"]})
    try:
        from floor import ask
        items.extend(ask.needs_items())
    except (Exception, SystemExit) as e:                    # noqa: BLE001
        # SystemExit: a fleet's store newer than this crew (store.connect).
        errors.append("ask: %s: %s" % (type(e).__name__, e))
    try:
        items.extend(parked_items())
        items.extend(order_items())
    except Exception as e:                                  # noqa: BLE001
        errors.append("parked: %s" % e)
    try:
        from floor import world
        items.extend(world.needs_items())
    except Exception as e:                                  # noqa: BLE001
        errors.append("world: %s" % e)
    items.sort(key=lambda x: x.get("at") or "", reverse=True)
    return {"items": items, "errors": errors, "planner_left_as_is": notes,
            "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def approve(source, ref, actor):
    """A planner proposal of the store (P-<n>, #1042) is applied as the App;
    one of the planner box's (its issue's number) is labelled `approved`, as
    before; a mechanic remedy is labelled `approved`."""
    if source == "planner" and _store_ref(ref):
        try:
            return plans.approve(ref.strip().upper(), actor)
        except SystemExit as e:
            return 503, {"ok": False, "error": "the planner's store cannot be opened: %s" % e}
    if source == "planner":
        return host_planner.approve(ref, actor)
    if source == "mechanic":
        home = _chair_home("mechanic")
        if not home:
            return 404, {"ok": False, "error": "no mechanic on this host (crew mechanic init)"}
        return host_planner.approve(ref, actor, repo=home)
    return 400, {"ok": False, "error": "only a planner proposal or a mechanic remedy is approved"}


def dismiss(ref, actor):
    for role, (_what, gref) in SERVICE_ROLES.items():
        if ref == gref:
            return retry_service(actor, role)
    st = _ask_state(ref)
    if st == "answered":
        return 400, {"ok": False, "error": "%s is an ask that was already answered" % ref}
    if st is not None:
        return 400, {"ok": False, "error": "%s is an ask: it is answered, not dismissed — answer it in crew-world, "
                                           "or with: crew queue answer %s --option <id> | --text <words>" % (ref, ref)}
    state = _state_dir()
    if not state:
        return 500, {"ok": False, "error": "the host's state directory is unreadable"}
    found = {f["id"]: f for f in (_cli_json(["sentinel", "--json"]) or [])}
    if ref not in found:
        return 404, {"ok": False, "error": "no open finding %r" % (ref,)}
    acks = _acks(state)
    acks[ref] = found[ref].get("since")
    os.makedirs(os.path.join(state, "sentinel"), exist_ok=True)
    with open(os.path.join(state, "sentinel", "acks.json"), "w", encoding="utf-8") as f:
        json.dump(acks, f, sort_keys=True)
    try:
        with open(os.path.join(state, "sentinel", "log.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                "event": "dismissed", "id": ref, "by": actor or "-"}) + "\n")
    except OSError:
        pass
    return 200, {"ok": True}


def spend():
    return _cli_json(["usage", "--json"]) or {"error": "crew usage --json gave no answer"}


def sentinel():
    return {"findings": _cli_json(["sentinel", "--json"]) or [], "cleared": _cleared()}


def _cleared(n=8):
    """The last N `cleared` events of the sentinel's log (#932, doc 09 §3.4)."""
    state = _state_dir()
    out = []
    try:
        with open(os.path.join(state, "sentinel", "log.jsonl"), encoding="utf-8") as f:
            for line in f:
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if isinstance(ev, dict) and ev.get("event") == "cleared":
                    out.append(ev)
    except OSError:
        return []
    return out[-n:][::-1]


def reject(source, ref, actor, reason=""):
    """(status, body): the operator's "no" (#932, Q7), journalled with the
    actor. planner/mechanic through the engine's App, as approve goes;
    sentinel as dismiss."""
    reason = " ".join(str(reason or "").split())[:500]
    if source == "sentinel":
        status, body = dismiss(str(ref or ""), actor)
        _journal_reject(actor, source, ref, status == 200, reason)
        return status, body
    if source == "planner" and _store_ref(ref):
        try:
            status, body = plans.dismiss(ref.strip().upper(), actor, reason)
        except SystemExit as e:
            status, body = 503, {"ok": False, "error": "the planner's store cannot be opened: %s" % e}
        _journal_reject(actor, source, ref, status == 200, reason)
        return status, body
    if source not in ("planner", "mechanic"):
        return 400, {"ok": False, "error": "source is planner, mechanic or sentinel, not %r" % (source,)}
    home = _chair_home(source)
    if not home:
        return 404, {"ok": False, "error": "no %s on this host (crew %s init)" % (source, source)}
    try:
        n = int(ref)
    except (TypeError, ValueError):
        return 400, {"ok": False, "error": "a %s's item is an issue number" % source}
    url = "https://github.com/%s/issues/%d" % (home, n)
    labels = ["rejected"] if source == "planner" else ["rejected", "done"]
    try:
        tok = engine.token_for(home.split("/", 1)[0])
        st, js = engine._request("POST", "/repos/%s/issues/%d/labels" % (home, n), bearer=tok,
                                 body={"labels": labels})
        if st not in (200, 201):
            _journal_reject(actor, source, n, False, reason)
            return 400, {"ok": False, "url": url,
                         "error": "GitHub refused the label (%s: %s) — the engine's App may lack issue write; "
                                  "reject it there: %s" % (st, engine._gh_message(js), url)}
        engine._request("POST", "/repos/%s/issues/%d/comments" % (home, n), bearer=tok,
                        body={"body": "Rejected by %s%s" % (actor or "an operator",
                                                             (": " + reason) if reason else ".")})
        engine._request("PATCH", "/repos/%s/issues/%d" % (home, n), bearer=tok,
                        body={"state": "closed", "state_reason": "not_planned"})
    except engine.EngineError as e:
        _journal_reject(actor, source, n, False, reason)
        return 400, {"ok": False, "url": url, "error": str(e)}
    _journal_reject(actor, source, "%s#%d" % (home, n), True, reason)
    if source == "planner":
        host_planner.snapshot(fresh=True)
    return 200, {"ok": True, "url": url, "labels": labels}


def _journal_reject(actor, source, ref, ok, reason):
    try:
        os.makedirs(engine.engine_dir(), mode=0o700, exist_ok=True)
        with open(os.path.join(engine.engine_dir(), "journal.log"), "a", encoding="utf-8") as f:
            f.write("%s actor=%s action=%s-reject ok=%s %s%s\n"
                    % (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), actor or "-", source,
                       "yes" if ok else "no", ref, (" reason=%s" % json.dumps(reason)) if reason else ""))
    except OSError:
        pass


def answer(ref, actor, option=None, text=None, fleet=None):
    """(status, body): the operator's answer to an open ask (floor/ask.py).
    A store newer than this release (one it cannot open) is 503, never a dead
    request."""
    from floor import ask
    try:
        return ask.answer(ref, actor, option=option, text=text, fleet=fleet or None)
    except SystemExit as e:
        return 503, {"ok": False, "error": "the ask's store cannot be opened: %s" % e}


def _ask_state(ref):
    """What REF names among the asks (floor/ask.py state), or None. An ask's
    item has no Dismiss, but today's page draws one for any action it does
    not know."""
    from floor import ask
    try:
        return ask.state(ref)
    except (Exception, SystemExit):                         # noqa: BLE001
        return None


def pressure(hours=24):
    """The Host tab's Pressure panel (#945-#947): `crew pressure --json`."""
    return _cli_json(["pressure", "--json", "--hours", str(hours)]) or {"error": "crew pressure --json gave no answer"}


def flow():
    """The Pressure panel's flow table (#948): `crew flow --json`, cached 15 min."""
    return _cli_json(["flow", "--json"]) or {"error": "crew flow --json gave no answer"}


def main(argv):
    """`crew queue [--json]` and `crew queue reject <source> <ref> [--reason
    <text>]` (#932): the CLI's face of the same functions the floor serves."""
    if argv[:1] == ["answer"]:
        args = argv[1:]
        usage = "usage: crew queue answer <box>:<id> (--option <id> | --text <words>)\n"
        if len(args) != 3 or args[1] not in ("--option", "--text"):
            sys.stderr.write(usage)
            return 2
        actor = os.environ.get("CREW_ACTOR") or os.environ.get("SUDO_USER") or os.environ.get("USER") or "cli"
        kw = {"option": args[2]} if args[1] == "--option" else {"text": args[2]}
        # `crew --fleet X queue answer`: that fleet's store only.
        kw["fleet"] = os.environ.get("CREW_QUEUE_FLEET") or None
        status, body = answer(args[0], actor, **kw)
        if status == 200:
            print("answered: %s" % args[0])
            return 0
        sys.stderr.write("crew queue answer: %s\n" % body.get("error", "refused"))
        return 2 if status == 400 else 1
    if argv[:1] == ["approve"]:
        args = argv[1:]
        if len(args) != 2:
            sys.stderr.write("usage: crew queue approve <planner|mechanic> <ref>\n")
            return 2
        actor = os.environ.get("CREW_ACTOR") or os.environ.get("SUDO_USER") or os.environ.get("USER") or "cli"
        status, body = approve(args[0], args[1], actor)
        if status == 200:
            print("approved: %s %s%s" % (args[0], args[1], (" — " + body["message"]) if body.get("message") else ""))
            return 0
        sys.stderr.write("crew queue approve: %s\n" % body.get("error", "refused"))
        return 1
    if argv[:1] == ["reject"]:
        args, reason = argv[1:], ""
        if "--reason" in args:
            i = args.index("--reason")
            if i + 1 >= len(args):
                sys.stderr.write("crew queue reject: --reason needs a value\n")
                return 2
            reason = args[i + 1]
            args = args[:i] + args[i + 2:]
        if len(args) != 2:
            sys.stderr.write("usage: crew queue reject <planner|mechanic|sentinel> <ref> [--reason <text>]\n")
            return 2
        actor = os.environ.get("CREW_ACTOR") or os.environ.get("SUDO_USER") or os.environ.get("USER") or "cli"
        status, body = reject(args[0], args[1], actor, reason)
        if status == 200:
            said = body.get("url") or body.get("message")
            print("rejected: %s %s%s" % (args[0], args[1], (" — " + said) if said else ""))
            return 0
        sys.stderr.write("crew queue reject: %s\n" % body.get("error", "refused"))
        return 2 if status == 400 and "is " in body.get("error", "") and "source" in body.get("error", "") else 1
    if argv not in ([], ["--json"]):
        sys.stderr.write("usage: crew queue [--json] | crew queue approve <source> <ref>"
                         " | crew queue reject <source> <ref> [--reason <text>]"
                         " | crew queue answer <box>:<id> (--option <id> | --text <words>)\n")
        return 2
    snap = snapshot()
    if argv == ["--json"]:
        print(json.dumps(snap, indent=1))
        return 0
    if not snap["items"]:
        print("Needs you: nothing waits on you")
    else:
        print("Needs you: %d" % len(snap["items"]))
        for it in snap["items"]:
            # A title may be the planner's words: printed escaped (plans.printable).
            print("  %-9s %-10s %-24s %s" % (it["source"], it.get("kind", ""), it.get("ref", ""),
                                             plans.printable(it.get("title", ""), 100)))
            if it.get("source") == "ask":
                q = it.get("ask") or {}
                ids = [o.get("id") for o in q.get("options") or [] if isinstance(o, dict)]
                print("            options: %s" % ", ".join(
                    "%s%s" % (i, " (recommended)" if i == q.get("recommended") else "") for i in ids))
            if it.get("url"):
                print("            %s" % it["url"])
    for d in snap.get("planner_left_as_is") or []:
        print("  planner left %s as is (%s, %s): %s" % (d["escalation"], d["ref"], d["at"], plans.printable(d["why"])))
    for e in snap["errors"]:
        print("  (unreadable) %s" % e)
    return 0
