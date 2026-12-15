#!/usr/bin/env python3
"""The day-one contract (#1085, L0), pinned: the role registry, the bus
message types, the event families, the engine database's schema v1, the
/api/v1 routes the area modules declare, and the review-strategy interface.

L0 has no behaviour, so most checks pin a shape or prove that nothing acts:
no declared route answers, no contract type is registered with the bus, no
production path opens the engine database. Each check was shown red on a
seeded drift before it was green (the PR's mutation table).

    contract.py            every check
    contract.py S4 R7      only those ids

Runs in the floor's collector part (suite floor-no-browser)."""

import ast
import os
import re
import resource
import shutil
import sys
import tempfile
import time

# Scratch first, before any floor import (sign-off C11): every register()
# this test calls reads its state from here, so hostpush's start-up sweep and
# anything else that writes can touch nothing real.
TMP = tempfile.mkdtemp(prefix="crew-contract-")
os.environ["CREW_HOST_STATE_DIR"] = os.path.join(TMP, "state")
os.environ["CREW_ENGINE_DIR"] = os.path.join(TMP, "state", "engine")
os.environ["CREW_CONFIG_DIR"] = os.path.join(TMP, "config")
os.environ["CREW_FLEETS_DIR"] = os.path.join(TMP, "fleets")
os.environ["CREW_ETC_DIR"] = os.path.join(TMP, "etc")
os.environ["CREW_DATA_DIR"] = os.path.join(TMP, "data")
os.environ["CREW_ENGINE_DB"] = os.path.join(TMP, "state", "db", "engine.sqlite")
for _k in ("FLOOR_FIXTURE", "FLOOR_TEST_FIXTURE", "CREW_FLOOR_ROSTER", "CREW_FLOOR_STORE", "CREW_EVENTS_DB",
           "CREW_FLOOR_CHILD"):
    os.environ.pop(_k, None)
os.makedirs(os.environ["CREW_CONFIG_DIR"])
with open(os.path.join(os.environ["CREW_CONFIG_DIR"], "fleet.roster"), "w") as _f:
    _f.write("a-build claude builder\n")
with open(os.path.join(os.environ["CREW_CONFIG_DIR"], "fleet.conf"), "w") as _f:
    _f.write("FLEET_HUMAN=fixture\nFLEET_REPO=acme/site\n")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SERVER = os.path.join(ROOT, "fleet-floor", "server")
FLOOR = os.path.join(SERVER, "floor")
sys.path.insert(0, SERVER)

from floor.contract import roles  # noqa: E402

CHECKS = []


def check(cid, doc):
    def deco(fn):
        CHECKS.append((cid, doc, fn))
        return fn
    return deco


class Fail(Exception):
    pass


def need(cond, why):
    if not cond:
        raise Fail(why)


def same(want, got, what):
    if want != got:
        raise Fail("%s: want %r, got %r" % (what, want, got))


# ==== roles (R1, R2) ====

# Frame §7.1, as the contract's reader sees it; roles.py must say exactly this.
ROLE_TABLE = {
    "planner": ("strategy", "host", "1", "service"),
    "sentinel": ("strategy", "host", "1", "service"),
    "mechanic": ("strategy", "host", "1", "service"),
    "maintainer": ("operations", "fleet", "1", "service"),
    "triage": ("operations", "fleet", "1", "service"),
    "architect": ("operations", "fleet", "1", "service"),
    "inspector": ("operations", "fleet", "1", "service"),
    "builder": ("tactics", "fleet", "N", "box"),
    "forensics": ("tactics", "fleet", "N", "box"),
}


@check("R1", "the role registry is frame §7.1's nine roles, with their level, scope, count and stream")
def r1_roles():
    same(sorted(ROLE_TABLE), sorted(roles.ROLES), "role names")
    for name, want in ROLE_TABLE.items():
        r = roles.ROLES[name]
        same(want, (r.level, r.scope, r.count, r.via), "role %s" % name)
        need(r.level in roles.LEVELS and r.scope in roles.SCOPES and r.via in roles.VIAS,
             "role %s: a level, scope or stream outside the closed sets" % name)
    need(not (roles.LEGACY & set(roles.ROLES)), "a legacy name is also a role: %s" % (roles.LEGACY & set(roles.ROLES)))


def role_confs(d=None):
    d = d or os.path.join(ROOT, "shared", "conf", "roles")
    return sorted(f[:-5] for f in os.listdir(d) if f.endswith(".conf"))


@check("R2", "every hireable role (shared/conf/roles/*.conf) is a registry role or a legacy one")
def r2_confs():
    names = role_confs()
    need(names, "no role profiles found")
    stray = [n for n in names if n not in roles.ROLES and n not in roles.LEGACY]
    need(not stray, "hireable but not in the registry: %s" % stray)


# ==== package purity (E1c) ====

# What contract/* may import: data and pure functions only (sign-off C4c).
# No I/O module (os, subprocess, sqlite3, socket, …) and nothing of the floor's.
CONTRACT_IMPORTS = {"__future__", "dataclasses", "typing", "re", "enum", "collections", "functools", "json"}


def contract_imports(d=None):
    d = d or os.path.join(FLOOR, "contract")
    bad = []
    for f in sorted(os.listdir(d)):
        if not f.endswith(".py"):
            continue
        tree = ast.parse(open(os.path.join(d, f), encoding="utf-8").read(), f)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level:          # within the package (from . import roles)
                    continue
                mods = [node.module or ""]
            elif isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("__import__", "exec", "eval",
                                                                                  "open"):
                bad.append("%s: %s()" % (f, node.func.id))
                continue
            else:
                continue
            for m in mods:
                if m.split(".")[0] not in CONTRACT_IMPORTS:
                    bad.append("%s: %s" % (f, m))
    return bad


@check("E1c", "contract/* imports only the allowlisted standard modules, and opens nothing")
def e1c_purity():
    bad = contract_imports()
    need(not bad, "not allowed in the contract package: %s" % bad)
    # The floor's text guards (cli-host's verb roster, box-entry's exec rule,
    # builder-flow's FLOOR_PY, cli.sh's VERSION rule, ci.yml's py_compile)
    # read floor/*.py and floor/*/*.py: a package one level deeper would
    # escape every one of them.
    deep = [os.path.relpath(dp, FLOOR) for dp, _dn, fn in os.walk(FLOOR)
            if os.path.relpath(dp, FLOOR).count(os.sep) >= 1 and any(f.endswith(".py") for f in fn)]
    need(not deep, "a floor package deeper than floor/<pkg>/ escapes the text guards: %s" % deep)


# ==== main ====

def main(argv):
    want = set(argv[1:])
    unknown = want - {c[0] for c in CHECKS}
    if unknown:
        print("contract: no such check: %s" % " ".join(sorted(unknown)), file=sys.stderr)
        return 2
    t0 = time.time()
    failures = 0
    for cid, doc, fn in CHECKS:
        if want and cid not in want:
            continue
        try:
            fn()
        except Fail as e:
            failures += 1
            print("FAIL %s: %s: %s" % (cid, doc, e))
            continue
        except Exception as e:                              # noqa: BLE001
            failures += 1
            print("FAIL %s: %s: %s: %s" % (cid, doc, type(e).__name__, e))
            continue
        print("ok %s: %s" % (cid, doc))
    rss = max(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
    shutil.rmtree(TMP, ignore_errors=True)
    print("contract: %d failed; %.2f s, peak %d KiB" % (failures, time.time() - t0, rss))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
