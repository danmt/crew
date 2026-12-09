"""The disk guard's findings (#993): the storage pool against its marks.

The host pass (shared/lib/host/disk.sh, `disk_guard_pass`) writes
`<state>/disk/survey.json` every pass: the pool's total and used bytes, its
level against the warn and critical marks (DISK_WARN_PCT, DISK_CRITICAL_PCT;
75 and 90 by the operator's ruling D9), every box's disk and snapshots, and
the gap — pool used less what the instances account for. The sentinel reads
it here:

    disk-warn      the pool is at or past the warn mark: the guard prunes
    disk-critical  the pool is at or past the critical mark: nothing is
                   admitted, no snapshot cut — it needs the operator

Two kinds, not one finding whose severity moves: the sentinel alerts on a
finding that OPENS, so a warn that turned critical under one id would never
tell anybody. At critical both are open; back under it, only the critical
clears.

BLIND IS NOT BACK UNDER. A survey older than STALE_S (the host pass that
writes it is not running) or one whose pool could not be read gives no new
level, so it never clears a level: the disk findings already open stay open,
and `disk-blind` opens beside them to say the reading is gone. A host that
never had a disk finding gets none for being blind (a restricted grant may
never read its pool). The levels themselves carry hysteresis: the guard keeps
a level until the pool is two points under its mark (disk.sh).

    disk.py findings --state <dir>     the findings as JSON, for a fixture
"""

import json
import os
import sys
import time

STALE_S = 3600


def _gib(b):
    return "%.1f GiB" % ((b or 0) / 2 ** 30)


def load(state_dir):
    try:
        with open(os.path.join(state_dir, "disk", "survey.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _blind(s, was, now, why):
    """The open disk findings, kept, and disk-blind beside them; nothing when
    none was open."""
    kept = [dict(f) for f in (was or {}).values()
            if f.get("kind") in ("disk-warn", "disk-critical")]
    if not kept:
        return []
    out = [{"kind": f["kind"], "subject": f["subject"], "severity": f["severity"],
            "what": f["what"], "evidence": f.get("evidence") or {},
            "human": f.get("needs_human", False)} for f in kept]
    last = (s or {}).get("last_readable") or {}
    out.append({"kind": "disk-blind", "subject": kept[0]["subject"], "severity": "warn",
                "what": "the storage pool reading is %s; the disk findings stay open until a reading clears them%s"
                        % (why, (" (last read %s at %s%%)" % (last.get("level"), last.get("pct"))) if last else ""),
                "evidence": {"why": why, "last_readable": last or None, "survey_at": (s or {}).get("at")},
                "human": True})
    return out


def findings(state_dir, now=None, was=None):
    """The disk findings firing now. `was` is the sentinel's open set: a blind
    or stale reading keeps the disk findings in it open."""
    now = now or time.time()
    s = load(state_dir)
    if not isinstance(s, dict):
        return _blind(None, was, now, "missing")
    pool = s.get("pool") or {}
    if now - (s.get("at") or 0) > STALE_S:
        return _blind(s, was, now, "stale (no host pass has written it for %d min)" % ((now - (s.get("at") or 0)) // 60))
    if not pool.get("readable"):
        return _blind(s, was, now, "blind (the pool could not be read)")
    level = s.get("level")
    if level not in ("warn", "critical"):
        return []
    marks = s.get("marks") or {}
    name = pool.get("name") or "pool"
    evidence = {"pool": name, "used_bytes": pool.get("used_bytes"), "total_bytes": pool.get("total_bytes"),
                "pct": pool.get("pct"), "marks": marks, "instances_bytes": s.get("instances_bytes"),
                "snapshots_bytes": s.get("snapshots_bytes"), "gap_bytes": s.get("gap_bytes"),
                "largest": sorted(({"box": b.get("box"), "used_bytes": b.get("used_bytes"),
                                    "snapshot_bytes": b.get("snapshot_bytes")}
                                   for b in s.get("boxes") or []),
                                  key=lambda b: -(b["used_bytes"] or 0))[:5]}
    head = "the storage pool %s is %s%% used (%s of %s; the instances account for %s, %s is a gap)" % (
        name, pool.get("pct"), _gib(pool.get("used_bytes")), _gib(pool.get("total_bytes")),
        _gib(s.get("instances_bytes")), _gib(s.get("gap_bytes")))
    out = [{"kind": "disk-warn", "subject": name, "severity": "warn",
            "what": "%s, past the %s%% warn mark: the guard prunes snapshots" % (head, marks.get("warn_pct")),
            "evidence": evidence}]
    if level == "critical":
        out.append({"kind": "disk-critical", "subject": name, "severity": "critical",
                    "what": "%s, past the %s%% critical mark: nothing is admitted and no snapshot cut until it is back under"
                            % (head, marks.get("critical_pct")),
                    "evidence": evidence, "human": True})
    return out


def main(argv):
    state = ""
    if len(argv) >= 3 and argv[0] == "findings" and argv[1] == "--state":
        state = argv[2]
    if not state:
        raise SystemExit("usage: disk.py findings --state <dir>")
    print(json.dumps(findings(state), sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
