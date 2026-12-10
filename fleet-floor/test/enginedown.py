#!/usr/bin/env python3
"""The engine is down (#985), offline: the tick's notes (maintain.health_note)
and the sentinel's engine-down finding (maintain.findings, sentinel.run).

Covered: what a note records for a pass that ran (exit 0 or 1), one that
did not (2, 4, killed), a refusal with and without its driver, another
driver, and exit 3; a note that cannot be written never raising; which
repositories are judged (a scheduled fleet's registry, last read as
driver=crew; never a fleet with HOST_SCHEDULE=off, another driver, or a
repository gone from the registry); the threshold, from the last pass that
ran or, never having run, from the first failure; the reason said (the
pass's error, or no step at all); the finding critical, needing a human,
naming its fleet and the two ways out; and through sentinel.run, opened
once, kept, and cleared when a pass runs.
"""

import json
import os
import shutil
import sys
import tempfile
import time

TMP = tempfile.mkdtemp(prefix="crew-enginedown-test.")
STATE = os.path.join(TMP, "state")
os.environ["CREW_HOST_STATE_DIR"] = STATE
os.environ["CREW_ENGINE_DIR"] = os.path.join(STATE, "engine")
os.environ.pop("CREW_MAINTAIN_DIR", None)
os.environ["CREW_CONFIG_DIR"] = os.path.join(TMP, "config")
os.environ["CREW_FLEETS_DIR"] = os.path.join(TMP, "no-fleets")
os.environ["CREW_ETC_DIR"] = os.path.join(TMP, "etc")
os.makedirs(os.environ["CREW_CONFIG_DIR"])
for name in ("fleet.roster", "fleet.conf", "repos.txt"):
    open(os.path.join(os.environ["CREW_CONFIG_DIR"], name), "w").close()

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "server"))
from floor import maintain, sentinel  # noqa: E402

failures = []
passed = 0


def t(name, want, got):
    global passed
    if want == got:
        passed += 1
        print("ok   enginedown: " + name)
    else:
        failures.append(name)
        print("FAIL enginedown: %s  — expected [%r] got [%r]" % (name, want, got))


def fleet(name, repos, conf=""):
    d = os.path.join(TMP, "fleets", name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "repos.txt"), "w") as f:
        f.write("# the work registry\n" + "".join(r + "\n" for r in repos))
    with open(os.path.join(d, "fleet.conf"), "w") as f:
        f.write(conf)
    return d


def rec(exit_code, repo="acme/site"):
    return {"repo": repo, "scope": "repo", "mode": "incremental", "ceremony": "0.8.0", "exit": exit_code,
            "result": maintain.EXIT_WORDS.get(exit_code, "killed"), "secs": 1, "api_core": 1,
            "api_graphql": 0, "failed_steps": []}


def first(found):
    """The first finding, or an empty one: a missing finding fails its
    assertion instead of crashing the suite."""
    return found[0] if found else {"what": "", "evidence": {}, "kind": None, "severity": None, "human": None,
                                   "fleet": None, "subject": None}


def reset():
    shutil.rmtree(os.path.join(STATE, "maintain"), ignore_errors=True)


T0 = 1_800_000_000
DOWN = maintain.ENGINE_DOWN_S


def main():
    # --- the notes ------------------------------------------------------------------------
    reset()
    maintain.health_note("Acme/Site", T0, rec=rec(0))
    n = maintain.health()["acme/site"]
    t("note-a-pass-that-ran", {"repo": "Acme/Site", "attempt": T0, "ran": T0, "driver": "crew"}, n)
    maintain.health_note("acme/site", T0 + 60, rec=rec(1))
    t("note-exit-1-ran-too", T0 + 60, maintain.health()["acme/site"]["ran"])
    for code in (2, 4, 124):
        reset()
        maintain.health_note("acme/site", T0, rec=rec(0))
        maintain.health_note("acme/site", T0 + 60, rec=rec(code))
        n = maintain.health()["acme/site"]
        t("note-exit-%d-did-not-run" % code, (T0, T0 + 60, T0 + 60, True),
          (n["ran"], n["attempt"], n["failing_since"], n["error"].startswith("acme/site: maintain")))
    maintain.health_note("acme/site", T0 + 120, error="GitHub could not be reached")
    n = maintain.health()["acme/site"]
    t("note-failing-since-holds-the-first-failure", (T0 + 60, "GitHub could not be reached", "crew"),
      (n["failing_since"], n["error"], n["driver"]))
    maintain.health_note("acme/site", T0 + 180, rec=rec(0))
    n = maintain.health()["acme/site"]
    t("note-a-pass-that-ran-clears-the-failure", (T0 + 180, None, None),
      (n["ran"], n.get("error"), n.get("failing_since")))

    reset()
    maintain.health_note("acme/new", T0, driver="crew", error="ceremony pin 0.7.14 is older than 0.8.0")
    maintain.health_note("acme/unread", T0, error="could not read .github/labels.conf (503: x)")
    maintain.health_note("acme/actions", T0, rec={"repo": "acme/actions", "skipped": "driver=actions"})
    maintain.health_note("acme/three", T0, rec=rec(3, "acme/three"))
    h = maintain.health()
    t("note-a-refusal-with-its-driver", ("crew", None, T0), (h["acme/new"]["driver"], h["acme/new"].get("ran"),
                                                             h["acme/new"]["failing_since"]))
    t("note-a-refusal-without-a-driver-names-none", None, h["acme/unread"].get("driver"))
    t("note-another-driver", ("actions", None), (h["acme/actions"]["driver"], h["acme/actions"].get("error")))
    t("note-exit-3-is-not-crew", True, h["acme/three"]["driver"].startswith("not crew"))
    maintain.health_note("acme/site", T0, rec=rec(0))
    maintain.health_note("acme/site", T0 + 60, error="x" * 1000)
    t("note-an-error-is-capped", maintain.HEALTH_ERROR_MAX, len(maintain.health()["acme/site"]["error"]))
    maintain.health_note("acme/site", T0 + 120, error="the token was not minted")
    t("note-a-refusal-keeps-the-driver-read-before", "crew", maintain.health()["acme/site"]["driver"])

    reset()
    os.makedirs(os.path.join(STATE, "maintain"))
    os.makedirs(os.path.join(STATE, "maintain", "health.json"))       # a directory: the write fails
    try:
        maintain.health_note("acme/site", T0, rec=rec(0))
        t("note-that-cannot-be-written-never-raises", True, True)
    except Exception as e:                                              # noqa: BLE001
        t("note-that-cannot-be-written-never-raises", True, repr(e))
    reset()

    # --- misses: attempts in a row without a pass -----------------------------------------
    reset()
    maintain.health_note("acme/site", T0, rec=rec(0))
    for i, code in enumerate((4, 2)):
        maintain.health_note("acme/site", T0 + 300 * (i + 1), rec=rec(code))
    t("note-misses-count-attempts", 2, maintain.health()["acme/site"]["misses"])
    maintain.health_note("acme/site", T0 + 900, rec=rec(0))
    t("note-a-pass-resets-misses", None, maintain.health()["acme/site"].get("misses"))

    # --- which repositories are judged ------------------------------------------------------
    fleets = {"alpha": fleet("alpha", ["acme/site", "Acme/New  # moved last week", "acme/actions", "both/repo"]),
              "beta": fleet("beta", ["beta/off"], conf="HOST_SCHEDULE=off\n"),
              "gamma": fleet("gamma", ["gamma/web"], conf="# HOST_SCHEDULE=off is not set here\n"),
              "zeta": fleet("zeta", ["both/repo"])}
    t("scheduled-repos-of-scheduled-fleets-first-fleet-by-name",
      {"acme/site": "alpha", "acme/new": "alpha", "acme/actions": "alpha", "both/repo": "alpha", "gamma/web": "gamma"},
      maintain.scheduled_repos(fleets))

    def ids(now):
        return sorted(f["subject"] for f in maintain.findings(STATE, fleets, now))

    def steps(first, last, repo="acme/site", every=1, outcome=None):
        """A step every STEP_S from FIRST to LAST; REPO attempted on every EVERY-th."""
        for i, at in enumerate(range(first, last + 1, maintain.STEP_S)):
            maintain.health_step(at)
            if i % every == 0:
                o = outcome(at) if outcome else rec(0)
                if isinstance(o, dict):
                    maintain.health_note(repo, at, rec=o)
                else:
                    maintain.health_note(repo, at, driver="crew", error=o)

    M = maintain.DOWN_MARGIN_S
    t("margin-is-down-plus-a-step", maintain.ENGINE_DOWN_S + maintain.STEP_S, M)

    # Healthy, every step and every third step: nothing, ever.
    reset()
    steps(T0, T0 + 6 * 3600)
    t("healthy-every-step-never-opens", [], ids(T0 + 6 * 3600 + 299))
    reset()
    flaps = set()
    for at in range(T0, T0 + 6 * 3600, maintain.STEP_S):
        maintain.health_step(at)
        if (at - T0) // maintain.STEP_S % 3 == 0:
            maintain.health_note("acme/site", at, rec=rec(0))
        for probe in (at, at + 150, at + 299):
            flaps.update(ids(probe))
    t("a-third-step-rotation-repository-never-flaps", set(), flaps)

    # Two exit-4s (a --pr burst holding the lock): never opens, whatever the clock says.
    reset()
    steps(T0, T0 + 900, outcome=lambda at: rec(0) if at == T0 else rec(4) if at in (T0 + 300, T0 + 600) else rec(0))
    t("two-exit-4s-never-open", [], ids(T0 + 600 + M))
    reset()
    steps(T0, T0 + 600, outcome=lambda at: rec(0) if at == T0 else rec(4))
    maintain.health_step(T0 + M + 100)
    t("two-misses-past-the-margin-still-do-not-open", [], ids(T0 + M + 100))

    # Three failed attempts in a row AND the margin.
    reset()
    steps(T0, T0 + 1200, outcome=lambda at: rec(0) if at == T0 else "GitHub could not be reached (timed out)")
    t("three-misses-within-the-margin-do-not-open", [], ids(T0 + M - 1))
    f = maintain.findings(STATE, fleets, T0 + M)
    t("misses-and-the-margin-open", ["acme/site"], [x["subject"] for x in f])
    f = first(f)
    t("finding-critical-for-a-human-in-its-fleet", ("engine-down", "critical", True, "alpha"),
      (f["kind"], f["severity"], f["human"], f["fleet"]))
    t("finding-says-the-attempts-and-the-reason", True,
      "its last 4 attempts failed, the last: GitHub could not be reached (timed out)" in f["what"])
    t("finding-names-both-ways-out", (True, True),
      ("dispatch the sweep from its Actions tab" in f["what"], "set driver=actions" in f["what"]))
    t("finding-says-how-long", True, "not maintained acme/site for 20 min" in f["what"])
    t("finding-evidence", {"last_ran": T0, "last_attempt": T0 + 1200, "last_step": T0 + 1200,
                           "failing_since": T0 + 300, "misses": 4,
                           "error": "GitHub could not be reached (timed out)", "down_after_s": M}, f["evidence"])

    # A third-step repository that fails: judged on its own attempts.
    reset()
    steps(T0, T0 + 3 * 900, every=3, outcome=lambda at: rec(0) if at == T0 else rec(2))
    t("a-third-step-repository-failing-opens-on-its-attempts", ["acme/site"], ids(T0 + 3 * 900 + 1))

    # No step at all: the notes stop; opens on time alone.
    reset()
    steps(T0, T0)
    t("no-step-within-the-margin", [], ids(T0 + M - 1))
    f = maintain.findings(STATE, fleets, T0 + M)
    t("no-step-past-the-margin-opens", (["acme/site"], True, True),
      ([x["subject"] for x in f], "no maintain step has run for 20 min" in first(f)["what"],
       "crew-maintain.timer" in first(f)["what"]))

    # Never ran since it moved: from its first failure.
    reset()
    steps(T0, T0 + 900, repo="acme/new", outcome=lambda at: "ceremony pin 0.7.14 is older than 0.8.0")
    got = maintain.findings(STATE, fleets, T0 + M)
    t("never-ran-opens-from-the-first-failure", (["acme/new"], True, True),
      ([x["subject"] for x in got], "never maintained acme/new" in first(got)["what"],
       "older than 0.8.0" in first(got)["what"]))

    # Not judged: another driver, an unscheduled fleet, a repository gone from the registry.
    reset()
    for repo, o in (("acme/actions", {"repo": "acme/actions", "skipped": "driver=actions"}),
                    ("beta/off", "x"), ("gone/away", "x")):
        steps(T0, T0 + 1500, repo=repo, outcome=lambda at, o=o: o)
    t("not-judged-other-driver-unscheduled-or-gone", [], ids(T0 + 1500 + M))
    t("findings-no-notes-no-findings", [], maintain.findings(os.path.join(TMP, "nowhere"), fleets, T0))

    # --- stale notes: left the registry, back later --------------------------------------
    reset()
    steps(T0, T0 + 600, outcome=lambda at: "x")            # failing, then the steps stop reaching it
    steps(T0 + 900, T0 + 6 * 3600, repo="gamma/web")        # other repositories still maintained
    t("a-note-the-steps-no-longer-reach-is-not-judged", [], ids(T0 + 6 * 3600 + 1))
    maintain.health_note("acme/site", T0 + 6 * 3600 + 300, driver="crew", error="x")
    n = maintain.health()["acme/site"]
    t("back-in-the-registry-starts-afresh", (1, T0 + 6 * 3600 + 300, None),
      (n["misses"], n["failing_since"], n.get("ran")))
    t("back-in-the-registry-does-not-alert-at-once", [], ids(T0 + 6 * 3600 + 301))
    maintain.health_step(T0 + 8 * 86400)
    t("a-note-unattempted-for-a-week-is-dropped", [], sorted(maintain.health()))

    # --- every refusal after a crew read carries the driver -------------------------------
    saved = (maintain.read_file, maintain.engine.repo_token)

    def fake_read(rel):
        def read(repo, path, token, deadline=None, ref=None):
            if path.endswith("labels.conf"):
                return "driver=crew\n"
            if isinstance(rel, Exception):
                raise rel
            return rel
        return read
    pin = "uses: heavy-duty/ceremony/.github/workflows/release.yml@%s\n"
    cases = (("a-missing-pin", "name: release\n"), ("two-pins", pin % "0.8.0" + pin % "0.8.1"),
             ("an-old-pin", pin % "0.7.14"),
             ("an-unreadable-release-yml", maintain.Unread("could not read release.yml (503: x)", 503)),
             ("github-unreachable", maintain.engine.EngineError("GitHub could not be reached (timed out)")))
    maintain.engine.repo_token = lambda repo, deadline=None: {"token": "t", "lost": [], "actor": "a[bot]"}
    for name, rel in cases:
        maintain.read_file = fake_read(rel)
        try:
            maintain.run("acme/site")
            got = ("NOT REFUSED", None)
        except maintain.Refused as e:
            got = ("Refused", e.driver)
        t("refusal-%s-carries-crew" % name, ("Refused", "crew"), got)
        reset()
        for k in range(4):
            import io
            maintain.tick(["acme/site"], out=io.StringIO())
        h = maintain.health()["acme/site"]
        began = h["failing_since"]
        maintain.health_step(began + 600)
        t("refusal-%s-alerts-after-the-threshold" % name, (4, ["acme/site"]), (h["misses"], ids(began + M)))
    maintain.read_file, maintain.engine.repo_token = saved

    # --- unreadable notes go blind, never clear ---------------------------------------------
    reset()
    shutil.rmtree(os.path.join(STATE, "sentinel"), ignore_errors=True)
    os.makedirs(os.path.join(STATE, "sched"), exist_ok=True)
    with open(os.path.join(STATE, "sched", "last.json"), "w") as fh:
        json.dump({"memory": {"awake_bytes": 2, "budget_bytes": 1}}, fh)
    steps(T0, T0 + 1200, outcome=lambda at: rec(0) if at == T0 else "x")
    out, opened, _ = sentinel.run(fleets, STATE, {}, now=T0 + M)
    t("sentinel-opens-engine-down", True, "engine-down:acme/site" in out)
    with open(os.path.join(STATE, "maintain", "health.json"), "w") as fh:
        fh.write("{not json")
    t("health-of-unreadable-notes-is-empty", {}, maintain.health())
    for shape in ("[]", '{"repos": []}'):
        with open(os.path.join(STATE, "maintain", "health.json.shape"), "w") as fh:
            fh.write(shape)
        os.replace(os.path.join(STATE, "maintain", "health.json"), os.path.join(STATE, "maintain", "health.keep"))
        os.replace(os.path.join(STATE, "maintain", "health.json.shape"), os.path.join(STATE, "maintain", "health.json"))
        try:
            got = [f["kind"] for f in maintain.findings(STATE, fleets, T0)]
        except Exception as e:                                          # noqa: BLE001
            got = repr(e)
        t("wrong-shaped-notes-%s-go-blind" % shape, ["engine-blind"], got)
        os.replace(os.path.join(STATE, "maintain", "health.keep"), os.path.join(STATE, "maintain", "health.json"))
    try:
        maintain.health_doc()
        t("health-doc-raises-for-unreadable-notes", "raised", "returned")
    except maintain.HealthUnreadable:
        t("health-doc-raises-for-unreadable-notes", "raised", "raised")
    out, opened, cleared = sentinel.run(fleets, STATE, {}, now=T0 + M + 300)
    t("unreadable-notes-keep-engine-down-and-open-engine-blind",
      (True, ["engine-blind:health"], []), ("engine-down:acme/site" in out, [f["id"] for f in opened],
                                             [f["id"] for f in cleared]))
    t("unreadable-notes-keep-the-other-detectors", True, "over-budget:host" in out)
    t("engine-blind-keeps-the-fleet", "alpha", (out.get("engine-down:acme/site") or {}).get("fleet"))
    maintain.health_note("acme/site", T0 + M + 400, rec=rec(0))
    aside = [x for x in os.listdir(os.path.join(STATE, "maintain")) if x.startswith("health.json.unreadable-")]
    t("a-note-moves-unreadable-notes-aside", (1, True), (len(aside), "reset_at" in maintain.health_doc()))
    out, opened, cleared = sentinel.run(fleets, STATE, {}, now=time.time() + 60)
    t("fresh-notes-stay-blind-for-the-margin", (True, True), ("engine-blind:health" in out, "engine-down:acme/site" in out))
    out, opened, cleared = sentinel.run(fleets, STATE, {}, now=time.time() + M + 60)
    t("after-the-margin-fresh-notes-judge", (False, False),
      ("engine-blind:health" in out, "engine-down:acme/site" in out))

    # A wrong-typed note is skipped alone.
    reset()
    steps(T0, T0 + 1200, outcome=lambda at: rec(0) if at == T0 else "x")
    doc = maintain.health_doc()
    doc["repos"]["gamma/web"] = "junk"
    doc["repos"]["acme/new"] = {"driver": "crew", "attempt": "yesterday", "misses": 9}
    with open(os.path.join(STATE, "maintain", "health.json"), "w") as fh:
        json.dump(doc, fh)
    try:
        t("a-bad-note-is-skipped-alone", ["acme/site"], ids(T0 + M))
    except Exception as e:                                              # noqa: BLE001
        t("a-bad-note-is-skipped-alone", ["acme/site"], repr(e))
    shutil.rmtree(os.path.join(STATE, "sentinel"), ignore_errors=True)
    try:
        out, _, _ = sentinel.run(fleets, STATE, {}, now=T0 + M)
        t("a-bad-note-never-stops-the-sentinel", (True, True), ("engine-down:acme/site" in out, "over-budget:host" in out))
    except Exception as e:                                              # noqa: BLE001
        t("a-bad-note-never-stops-the-sentinel", (True, True), repr(e))
    maintain.health_step(T0 + M)
    t("a-step-drops-a-bad-note", False, "gamma/web" in maintain.health())
    doc = maintain.health_doc()
    doc["repos"]["acme/new"] = {"driver": "crew", "attempt": "yesterday", "misses": 9}
    with open(os.path.join(STATE, "maintain", "health.json"), "w") as fh:
        json.dump(doc, fh)
    maintain.health_note("acme/new", T0 + M, driver="crew", error="x")
    t("a-bad-note-noted-again-starts-afresh", (T0 + M, 1), (maintain.health().get("acme/new", {}).get("attempt"),
                                                           maintain.health().get("acme/new", {}).get("misses")))

    # --- through the sentinel: opened once, cleared when a pass runs ------------------------
    reset()
    shutil.rmtree(os.path.join(STATE, "sentinel"), ignore_errors=True)
    os.remove(os.path.join(STATE, "sched", "last.json"))
    steps(T0, T0 + 1200, outcome=lambda at: rec(0) if at == T0 else "the engine's App lacks checks")
    _o, opened, _c = sentinel.run(fleets, STATE, {}, now=T0 + M - 1)
    t("sentinel-nothing-within-the-margin", [], [f["id"] for f in opened])
    out, opened, _c = sentinel.run(fleets, STATE, {}, now=T0 + M)
    t("sentinel-opens-engine-down-for-a-human-in-its-fleet", (["engine-down:acme/site"], True, "alpha"),
      ([f["id"] for f in opened], (out.get("engine-down:acme/site") or {}).get("needs_human"),
       (out.get("engine-down:acme/site") or {}).get("fleet")))
    _o, opened, _c = sentinel.run(fleets, STATE, {}, now=T0 + M + 60)
    t("sentinel-opens-it-once", [], [f["id"] for f in opened])
    maintain.health_step(T0 + M + 100)
    maintain.health_note("acme/site", T0 + M + 100, rec=rec(0))
    out, _o, cleared = sentinel.run(fleets, STATE, {}, now=T0 + M + 120)
    t("sentinel-clears-it-when-a-pass-runs", (["engine-down:acme/site"], False),
      ([f["id"] for f in cleared], "engine-down:acme/site" in out))
    log = [json.loads(ln)["event"] for ln in open(os.path.join(STATE, "sentinel", "log.jsonl"))]
    t("sentinel-logs-the-two-edges", ["opened", "cleared"], log)

if __name__ == "__main__":
    try:
        main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print("enginedown: passed %d, failed %d" % (passed, len(failures)))
    sys.exit(1 if failures else 0)
