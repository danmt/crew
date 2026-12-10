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

    # --- which repositories are judged ------------------------------------------------------
    fleets = {"alpha": fleet("alpha", ["acme/site", "Acme/New  # moved last week", "acme/actions"]),
              "beta": fleet("beta", ["beta/off"], conf="HOST_SCHEDULE=off\n"),
              "gamma": fleet("gamma", ["gamma/web"], conf="# HOST_SCHEDULE=off is not set here\n")}
    t("scheduled-repos-of-scheduled-fleets",
      {"acme/site": "alpha", "acme/new": "alpha", "acme/actions": "alpha", "gamma/web": "gamma"},
      maintain.scheduled_repos(fleets))

    def ids(now):
        return sorted(f["subject"] for f in maintain.findings(STATE, fleets, now))

    reset()
    maintain.health_note("acme/site", T0, rec=rec(0))
    maintain.health_note("acme/actions", T0 - 99999, rec={"repo": "acme/actions", "skipped": "driver=actions"})
    maintain.health_note("beta/off", T0 - 99999, rec=rec(0, "beta/off"))
    maintain.health_note("gone/away", T0 - 99999, rec=rec(0, "gone/away"))
    maintain.health_note("acme/unread", T0 - 99999, error="could not read .github/labels.conf (503: x)")
    t("findings-none-within-the-threshold", [], ids(T0 + DOWN))
    t("findings-past-the-threshold-from-the-last-pass-that-ran", ["acme/site"], ids(T0 + DOWN + 1))

    # Still attempted, still failing: the pass's own reason.
    maintain.health_note("acme/site", T0 + DOWN, error="GitHub could not be reached (timed out)")
    f = maintain.findings(STATE, fleets, T0 + DOWN + 60)[0]
    t("finding-critical-for-a-human-in-its-fleet", ("engine-down", "acme/site", "critical", True, "alpha"),
      (f["kind"], f["subject"], f["severity"], f["human"], f["fleet"]))
    t("finding-says-the-pass's-reason", True, "GitHub could not be reached (timed out)" in f["what"])
    t("finding-names-both-ways-out", (True, True),
      ("dispatch the sweep from its Actions tab" in f["what"], "set driver=actions" in f["what"]))
    t("finding-says-how-long", True, "for 16 min" in f["what"])
    t("finding-evidence", {"last_ran": T0, "last_attempt": T0 + DOWN, "failing_since": T0 + DOWN,
                           "error": "GitHub could not be reached (timed out)", "down_after_s": DOWN}, f["evidence"])

    # No step at all: the notes stopped.
    f = maintain.findings(STATE, fleets, T0 + 3 * DOWN)[0]
    t("finding-no-step-at-all-says-so", (True, True),
      ("no maintain step has tried it for 30 min" in f["what"], "crew-maintain.timer" in f["what"]))

    # Never ran since it moved: from its first failure.
    maintain.health_note("acme/new", T0, driver="crew", error="ceremony pin 0.7.14 is older than 0.8.0")
    t("findings-never-ran-waits-the-threshold-from-the-first-failure", [], ids(T0 + DOWN))
    maintain.health_note("acme/new", T0 + DOWN, driver="crew", error="ceremony pin 0.7.14 is older than 0.8.0")
    got = [f for f in maintain.findings(STATE, fleets, T0 + DOWN + 1) if f["subject"] == "acme/new"]
    t("finding-never-ran-says-never", (1, True, True),
      (len(got), "never maintained acme/new" in got[0]["what"], "older than 0.8.0" in got[0]["what"]))
    t("findings-no-notes-no-findings", [], maintain.findings(os.path.join(TMP, "nowhere"), fleets, T0))

    # --- through the sentinel ---------------------------------------------------------------
    reset()
    shutil.rmtree(os.path.join(STATE, "sentinel"), ignore_errors=True)
    maintain.health_note("acme/site", T0, rec=rec(0))
    _out, opened, _cleared = sentinel.run(fleets, STATE, {}, now=T0 + 60)
    t("sentinel-nothing-while-the-engine-runs", [], [f["id"] for f in opened])
    maintain.health_note("acme/site", T0 + DOWN, error="the engine's App lacks checks on acme/site")
    out, opened, _cleared = sentinel.run(fleets, STATE, {}, now=T0 + DOWN + 60)
    t("sentinel-opens-engine-down", (["engine-down:acme/site"], True, "alpha"),
      ([f["id"] for f in opened], out["engine-down:acme/site"]["needs_human"], out["engine-down:acme/site"]["fleet"]))
    _out, opened, _cleared = sentinel.run(fleets, STATE, {}, now=T0 + DOWN + 120)
    t("sentinel-opens-it-once", [], [f["id"] for f in opened])
    maintain.health_note("acme/site", T0 + DOWN + 150, rec=rec(0))
    out, _opened, cleared = sentinel.run(fleets, STATE, {}, now=T0 + DOWN + 180)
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
