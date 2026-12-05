"""pressure.py — how much the host's limits slow the work down (#945-#948).

The host pass (shared/lib/host/sched.sh) writes its decisions to
sched/last.json every tick; `record` folds each one into
sched/history.sqlite, and `report` reads the history back as the Host tab's
Pressure panel and `crew pressure --json` show it:

  contention (#945)  box-hours held, by cause; time from a reason to the
                     wake, by class; the queue's depth and longest wait
  capacity   (#946)  awake memory against the budget, memory held by idle
                     boxes, stops for room, the time a box takes to boot
  accounts   (#947)  hours each login spent LIMITED, its headroom against
                     what it had used when it last hit its limit, and the
                     sessions that died at launch or skipped for budget
  flow       (#948)  `fold-flow`: lead time from ready to merged, review
                     rounds, CI wait, throughput and cost per merged PR, off
                     the engine App's GraphQL (cli/crew `crew flow`)

Stdlib only. Every number names its window; nothing is projected."""

import argparse
import json
import os
import sqlite3
import sys
import time
from datetime import datetime, timezone

# What a held candidate waited on, from the host pass's own reason text.
CAUSES = ("memory", "cpu", "caps", "spend", "limited")
CLASSES = {0: "attention", 1: "in flight", 2: "ready", 3: "board"}
KEEP_DAYS = 30
# A pass stands for the time since the one before it, up to this: a host
# that was down for a day did not hold anything for a day.
MAX_PASS_S = 900
DEFAULT_PASS_S = 300

SCHEMA = """
CREATE TABLE IF NOT EXISTS passes (
  at INTEGER PRIMARY KEY, dt INTEGER NOT NULL,
  awake_bytes INTEGER, budget_bytes INTEGER, idle_bytes INTEGER,
  cpu_awake INTEGER, cpu_budget INTEGER,
  awake INTEGER, held INTEGER, admitted INTEGER, evicted INTEGER,
  longest_wait INTEGER);
CREATE TABLE IF NOT EXISTS holds (
  at INTEGER, box TEXT, fleet TEXT, login TEXT, cause TEXT, class INTEGER, dt INTEGER);
CREATE INDEX IF NOT EXISTS holds_at ON holds(at);
CREATE TABLE IF NOT EXISTS wakes (
  at INTEGER, box TEXT, fleet TEXT, class INTEGER, wait_s INTEGER);
CREATE INDEX IF NOT EXISTS wakes_at ON wakes(at);
CREATE TABLE IF NOT EXISTS boots (at INTEGER, box TEXT, seconds INTEGER);
"""


def _epoch(iso):
    if not iso:
        return None
    try:
        return int(datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp())
    except ValueError:
        return None


def _iso(t):
    return datetime.fromtimestamp(int(t), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def cause_of(reason):
    """The cause a hold's reason names (the strings sched_host_pass writes)."""
    r = (reason or "").lower()
    if r.startswith("memory:") or r.startswith("the host has"):
        return "memory"
    if r.startswith("cpu:"):
        return "cpu"
    if r.startswith("spend:"):
        return "spend"
    if "limited" in r:
        return "limited"
    return "caps"            # the host cap, a fleet's cap


def connect(state):
    d = os.path.join(state, "sched")
    os.makedirs(d, exist_ok=True)
    conn = sqlite3.connect(os.path.join(d, "history.sqlite"), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def record(state, last=None):
    """Fold one host pass (sched/last.json) into the history; idempotent per pass."""
    path = last or os.path.join(state, "sched", "last.json")
    try:
        with open(path) as fh:
            js = json.load(fh)
    except (OSError, ValueError):
        return False
    at = _epoch(js.get("at"))
    if at is None:
        return False
    conn = connect(state)
    with conn:
        if conn.execute("SELECT 1 FROM passes WHERE at = ?", (at,)).fetchone():
            return False
        prev = conn.execute("SELECT MAX(at) FROM passes WHERE at < ?", (at,)).fetchone()[0]
        dt = min(MAX_PASS_S, at - prev) if prev else DEFAULT_PASS_S
        queue = js.get("queue") or []
        held = [q for q in queue if q.get("decision") == "held"]
        admitted = [q for q in queue if q.get("decision") == "admitted"]
        longest = 0
        for q in held:
            s = _epoch(q.get("since"))
            if s is not None:
                longest = max(longest, at - s)
        mem, cpu = js.get("memory") or {}, js.get("cpu") or {}
        conn.execute(
            "INSERT INTO passes VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (at, dt, mem.get("awake_bytes", 0), mem.get("budget_bytes", 0), mem.get("idle_bytes", 0),
             cpu.get("awake", 0), cpu.get("budget", 0), len(js.get("awake") or []),
             len(held), len(admitted), int(js.get("evicted") or 0), longest))
        for q in held:
            conn.execute("INSERT INTO holds VALUES (?,?,?,?,?,?,?)",
                         (at, q.get("box"), q.get("fleet"), q.get("login") or "-",
                          cause_of(q.get("reason")), int(q.get("class", 2)), dt))
        for q in admitted:
            s = _epoch(q.get("since"))
            if s is not None and s <= at:
                conn.execute("INSERT INTO wakes VALUES (?,?,?,?,?)",
                             (at, q.get("box"), q.get("fleet"), int(q.get("class", 2)), at - s))
        for b in js.get("boots") or []:
            conn.execute("INSERT INTO boots VALUES (?,?,?)", (at, b.get("box"), int(b.get("seconds") or 0)))
        cut = at - KEEP_DAYS * 86400
        for t in ("passes", "holds", "wakes", "boots"):
            conn.execute("DELETE FROM %s WHERE at < ?" % t, (cut,))
    conn.close()
    return True


def _pct(vals, p):
    if not vals:
        return None
    v = sorted(vals)
    k = (len(v) - 1) * p / 100.0
    lo = int(k)
    hi = min(lo + 1, len(v) - 1)
    return int(round(v[lo] + (v[hi] - v[lo]) * (k - lo)))


def report(state, hours=24, spend=None, now=None):
    """The Pressure panel's numbers over the last HOURS, bucketed by hour."""
    now = int(now or time.time())
    start = now - hours * 3600
    # Hour buckets aligned to the clock, the current hour last.
    first = (start // 3600 + 1) * 3600
    edges = [first + i * 3600 for i in range(hours)]
    conn = connect(state)
    passes = conn.execute("SELECT * FROM passes WHERE at > ? ORDER BY at", (start,)).fetchall()
    holds = conn.execute("SELECT * FROM holds WHERE at > ?", (start,)).fetchall()
    wakes = conn.execute("SELECT * FROM wakes WHERE at > ?", (start,)).fetchall()
    boots = conn.execute("SELECT * FROM boots WHERE at > ?", (start,)).fetchall()
    week = conn.execute("SELECT login, cause, SUM(dt) AS s, COUNT(DISTINCT at) AS n FROM holds "
                        "WHERE at > ? AND cause = 'limited' GROUP BY login", (now - 7 * 86400,)).fetchall()
    conn.close()

    def bucket(t):
        i = (t - first) // 3600 + 1
        return max(0, min(hours - 1, i))
    hourly = [{"hour": _iso(e - 3600), "awake_bytes": 0, "peak_bytes": 0, "budget_bytes": 0,
               "idle_bytes": 0, "held": 0.0, "passes": 0,
               "wait_s": {c: 0 for c in CAUSES}} for e in edges]
    for p in passes:
        h = hourly[bucket(p["at"])]
        h["passes"] += 1
        h["awake_bytes"] += p["awake_bytes"] or 0
        h["peak_bytes"] = max(h["peak_bytes"], p["awake_bytes"] or 0)
        h["budget_bytes"] = max(h["budget_bytes"], p["budget_bytes"] or 0)
        h["idle_bytes"] += p["idle_bytes"] or 0
        h["held"] += p["held"] or 0
    for h in hourly:
        n = h.pop("passes")
        if n:
            h["awake_bytes"] //= n
            h["idle_bytes"] //= n
            h["held"] = round(h["held"] / n, 2)
        else:
            h["awake_bytes"] = h["peak_bytes"] = h["budget_bytes"] = h["idle_bytes"] = None
            h["held"] = None
    by_cause = {c: 0 for c in CAUSES}
    for r in holds:
        c = r["cause"] if r["cause"] in by_cause else "caps"
        hourly[bucket(r["at"])]["wait_s"][c] += r["dt"]
        by_cause[c] += r["dt"]
    by_class = {}
    for w in wakes:
        by_class.setdefault(int(w["class"]), []).append(int(w["wait_s"]))
    wake_rows = []
    for c in sorted(CLASSES):
        v = by_class.get(c, [])
        wake_rows.append({"class": c, "name": CLASSES[c], "n": len(v),
                          "p50_s": _pct(v, 50), "p90_s": _pct(v, 90)})
    allw = [int(w["wait_s"]) for w in wakes]
    last = passes[-1] if passes else None
    util = [p["awake_bytes"] / p["budget_bytes"] for p in passes if p["budget_bytes"]]
    held_now = [r for r in holds if last and r["at"] == last["at"]]
    out = {
        "at": _iso(now), "hours": hours, "passes": len(passes),
        "now": None if not last else {
            "at": _iso(last["at"]), "awake": last["awake"], "held": last["held"],
            "awake_bytes": last["awake_bytes"], "budget_bytes": last["budget_bytes"],
            "idle_bytes": last["idle_bytes"], "cpu_awake": last["cpu_awake"],
            "cpu_budget": last["cpu_budget"], "longest_wait_s": last["longest_wait"],
            "held_by_cause": {c: sum(1 for r in held_now if r["cause"] == c) for c in CAUSES}},
        "contention": {
            "held_box_hours": round(sum(by_cause.values()) / 3600.0, 1),
            "by_cause_s": by_cause,
            "wake_p50_s": _pct(allw, 50), "wake_p90_s": _pct(allw, 90), "wakes": len(allw),
            "wake_by_class": wake_rows,
            "longest_wait_s": max([p["longest_wait"] or 0 for p in passes] or [0]),
        },
        "capacity": {
            "utilization_avg": round(sum(util) / len(util), 3) if util else None,
            "utilization_peak": round(max(util), 3) if util else None,
            "idle_bytes_avg": (sum(p["idle_bytes"] or 0 for p in passes) // len(passes)) if passes else None,
            "evicted": sum(p["evicted"] or 0 for p in passes),
            "boot_p50_s": _pct([b["seconds"] for b in boots], 50),
            "boot_p90_s": _pct([b["seconds"] for b in boots], 90),
            "boots": len(boots),
        },
        "hourly": hourly,
        "accounts": accounts(spend or {}, {r["login"]: r["s"] for r in week}),
    }
    return out


def accounts(spend, limited_s):
    """Per login: hours held LIMITED in 7 d (the host's own holds), tokens in
    7 d against what it had used when it last hit its limit, and the sessions
    it wasted — died at launch in 24 h."""
    rows = {}
    for a in spend.get("by_account") or []:
        name = a.get("account") or "-"
        used = ((a.get("7d") or {}).get("tokens")) or 0
        last = a.get("last_limit") or {}
        ceiling = last.get("tokens_7d_before") or 0
        rows[name] = {"account": name, "tokens_7d": used, "limit_hits": a.get("limit_hits", 0),
                      "last_limit": last.get("at"), "ceiling_tokens": ceiling or None,
                      "headroom": (round(1 - used / ceiling, 3) if ceiling else None),
                      "limited_hours_7d": 0.0, "wasted_24h": 0}
    for login, s in limited_s.items():
        r = rows.setdefault(login, {"account": login, "tokens_7d": 0, "limit_hits": 0, "last_limit": None,
                                    "ceiling_tokens": None, "headroom": None,
                                    "limited_hours_7d": 0.0, "wasted_24h": 0})
        r["limited_hours_7d"] = round((s or 0) / 3600.0, 1)
    pools = {}
    for d in spend.get("dying_at_launch") or []:
        pools[d.get("account") or "-"] = pools.get(d.get("account") or "-", 0) + int(d.get("n") or 0)
    for k, n in pools.items():
        if k in rows:
            rows[k]["wasted_24h"] += n
    return sorted(rows.values(), key=lambda r: (r["headroom"] if r["headroom"] is not None else 2, r["account"]))


# ---- flow (#948) -------------------------------------------------------------

def fold_flow(pages, spend=None, now=None, days=7):
    """PAGES: {repo: graphql-response}; merged PRs in the last DAYS. Per repo
    and overall: throughput, lead time from `ready` on the closing issue (or
    the PR's opening) to merge, review rounds, CI wait on the merged head,
    and the fleet's 7 d cost per merged PR."""
    now = int(now or time.time())
    cut = now - days * 86400
    rows, allrows = [], {"lead": [], "open": [], "rounds": [], "ci": [], "merged": 0}
    cost = {}
    for f in (spend or {}).get("by_fleet") or []:
        cost[f.get("fleet")] = ((f.get("7d") or {}).get("cost_usd"))
    for repo, js in sorted(pages.items()):
        prs = (((js or {}).get("data") or {}).get("repository") or {}).get("pullRequests", {}).get("nodes") or []
        lead, opened, rounds, ci = [], [], [], []
        n = 0
        for pr in prs:
            m = _epoch(pr.get("mergedAt"))
            if m is None or m < cut:
                continue
            n += 1
            c = _epoch(pr.get("createdAt"))
            if c is not None:
                opened.append(m - c)
            ready = None
            for iss in ((pr.get("closingIssuesReferences") or {}).get("nodes") or []):
                for ev in ((iss.get("timelineItems") or {}).get("nodes") or []):
                    if ((ev.get("label") or {}).get("name")) == "ready":
                        t = _epoch(ev.get("createdAt"))
                        if t is not None and (ready is None or t < ready):
                            ready = t
            start = ready if ready is not None else c
            if start is not None:
                lead.append(m - start)
            rounds.append(sum(1 for r in ((pr.get("reviews") or {}).get("nodes") or [])
                              if r.get("state") in ("CHANGES_REQUESTED", "APPROVED", "COMMENTED")))
            runs = []
            for cm in ((pr.get("commits") or {}).get("nodes") or []):
                commit = cm.get("commit") or {}
                # The head's check runs, from its status rollup: the latest run
                # of each check. A page cached before the rollup reads its suites.
                found = list((((commit.get("statusCheckRollup") or {}).get("contexts") or {}).get("nodes") or []))
                for su in ((commit.get("checkSuites") or {}).get("nodes") or []):
                    found += ((su.get("checkRuns") or {}).get("nodes") or [])
                for cr in found:
                    a, b = _epoch((cr or {}).get("startedAt")), _epoch((cr or {}).get("completedAt"))
                    if a is not None and b is not None:
                        runs.append((a, b))
            if runs:
                ci.append(max(b for _a, b in runs) - min(a for a, _b in runs))
        fleet = (js or {}).get("fleet")
        row = {"repo": repo, "fleet": fleet, "merged": n,
               "lead_p50_s": _pct(lead, 50), "lead_p90_s": _pct(lead, 90),
               "open_p50_s": _pct(opened, 50),
               "rounds_avg": round(sum(rounds) / len(rounds), 1) if rounds else None,
               "ci_p50_s": _pct(ci, 50)}
        rows.append(row)
        allrows["lead"] += lead
        allrows["open"] += opened
        allrows["rounds"] += rounds
        allrows["ci"] += ci
        allrows["merged"] += n
    by_fleet = {}
    for r in rows:
        by_fleet.setdefault(r["fleet"], 0)
        by_fleet[r["fleet"]] += r["merged"]
    for r in rows:
        c = cost.get(r["fleet"])
        r["cost_per_merged_usd"] = (round(c / by_fleet[r["fleet"]], 2)
                                    if c is not None and by_fleet.get(r["fleet"]) else None)
    total_cost = sum(v for k, v in cost.items() if v is not None and k in by_fleet)
    return {"at": _iso(now), "days": days, "repos": rows, "total": {
        "merged": allrows["merged"], "lead_p50_s": _pct(allrows["lead"], 50),
        "lead_p90_s": _pct(allrows["lead"], 90), "open_p50_s": _pct(allrows["open"], 50),
        "rounds_avg": round(sum(allrows["rounds"]) / len(allrows["rounds"]), 1) if allrows["rounds"] else None,
        "ci_p50_s": _pct(allrows["ci"], 50),
        "cost_per_merged_usd": round(total_cost / allrows["merged"], 2) if allrows["merged"] and total_cost else None}}


# One page per repository. GitHub refuses a query past its resource limits
# ("Resource limits for this query exceeded"), so the head's checks come from
# its status rollup, one connection, never suites x runs (#963): 50 PRs x 10
# suites x 30 runs was refused on a busy repository.
FLOW_QUERY = """query($owner:String!,$name:String!){repository(owner:$owner,name:$name){
pullRequests(states:MERGED,first:50,orderBy:{field:UPDATED_AT,direction:DESC}){nodes{
number createdAt mergedAt
reviews(first:30){nodes{state}}
closingIssuesReferences(first:3){nodes{timelineItems(first:30,itemTypes:LABELED_EVENT){nodes{... on LabeledEvent{createdAt label{name}}}}}}
commits(last:1){nodes{commit{statusCheckRollup{contexts(first:50){nodes{... on CheckRun{startedAt completedAt}}}}}}}
}}}}"""


def _load(path):
    if not path:
        return {}
    try:
        with open(path) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pressure.py")
    sub = ap.add_subparsers(dest="verb", required=True)
    r = sub.add_parser("record")
    r.add_argument("--state", required=True)
    r.add_argument("--last")
    p = sub.add_parser("report")
    p.add_argument("--state", required=True)
    p.add_argument("--hours", type=int, default=24)
    p.add_argument("--spend", help="crew usage --json output")
    p.add_argument("--now", type=int)
    f = sub.add_parser("fold-flow")
    f.add_argument("--page", action="append", default=[], metavar="REPO=FLEET=FILE")
    f.add_argument("--spend")
    f.add_argument("--now", type=int)
    sub.add_parser("flow-query")
    a = ap.parse_args(argv)
    if a.verb == "record":
        print("recorded" if record(a.state, a.last) else "unchanged")
    elif a.verb == "report":
        print(json.dumps(report(a.state, max(1, min(a.hours, 24 * 30)), _load(a.spend), a.now)))
    elif a.verb == "fold-flow":
        pages = {}
        for spec in a.page:
            repo, fleet, path = spec.split("=", 2)
            js = _load(path)
            if isinstance(js, dict):
                js["fleet"] = fleet
            pages[repo] = js
        print(json.dumps(fold_flow(pages, _load(a.spend), a.now)))
    elif a.verb == "flow-query":
        print(FLOW_QUERY)
    return 0


if __name__ == "__main__":
    sys.exit(main())
