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
never read its pool) — unless the gates hold its level at critical (the
survey's `held`), which opens disk-critical so a lost findings.json still
alerts. A level the operator released (`crew disk release`) leaves disk-blind
alone. The levels themselves carry hysteresis: the guard keeps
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


def _blind(s, was, now, why, fresh):
    """While the reading is gone: the open disk findings, kept, and disk-blind
    beside them. A fresh survey whose level the gates HOLD at critical opens
    disk-critical even when nothing was open (a lost findings.json still
    alerts); one the operator released (crew disk release) keeps disk-blind
    alone. Nothing when nothing is open, held or released."""
    s = s or {}
    pool = (s.get("pool") or {}).get("name") or "pool"
    last = s.get("last_readable") or {}
    released = s.get("released") if fresh else None
    kept = [] if released else [
        {"kind": f["kind"], "subject": f["subject"], "severity": f["severity"],
         "what": f["what"], "evidence": f.get("evidence") or {},
         "human": f.get("needs_human", False)}
        for f in (was or {}).values() if f.get("kind") in ("disk-warn", "disk-critical")]
    held = fresh and s.get("held") and s.get("level") == "critical"
    if held and not any(f["kind"] == "disk-critical" for f in kept):
        kept.append({"kind": "disk-critical", "subject": pool, "severity": "critical",
                     "what": "the storage pool %s cannot be read, and the gates hold it at critical since %s "
                             "(its last reading, %s%%): nothing is admitted and no snapshot cut until it reads "
                             "back under, or the operator releases it (crew disk release)"
                             % (pool, s.get("held_since") or "?", last.get("pct", "?")),
                     "evidence": {"held_since": s.get("held_since"), "last_readable": last or None},
                     "human": True})
    if not kept and not released:
        return []
    subject = kept[0]["subject"] if kept else pool
    what = "the storage pool reading is %s; the disk findings stay open until a reading clears them%s" % (
        why, (" (last read %s at %s%%)" % (last.get("level"), last.get("pct"))) if last else "")
    if released:
        what = "the storage pool reading is %s; the held critical level was released by %s at %s (crew disk release)" % (
            why, released.get("by"), released.get("at"))
    kept.append({"kind": "disk-blind", "subject": subject, "severity": "warn", "what": what,
                 "evidence": {"why": why, "last_readable": last or None, "survey_at": s.get("at"),
                              "held": bool(held), "released": released},
                 "human": True})
    return kept


def findings(state_dir, now=None, was=None):
    """The disk findings firing now. `was` is the sentinel's open set: a blind
    or stale reading keeps the disk findings in it open."""
    now = now or time.time()
    s = load(state_dir)
    if not isinstance(s, dict):
        return _blind(None, was, now, "missing", False)
    pool = s.get("pool") or {}
    if now - (s.get("at") or 0) > STALE_S:
        return _blind(s, was, now, "stale (no host pass has written it for %d min)" % ((now - (s.get("at") or 0)) // 60), False)
    if not pool.get("readable"):
        return _blind(s, was, now, "blind (the pool could not be read)", True)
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


def sleep_findings(state_dir, now=None):
    """Deep sleep's trouble (#993 r2), from the host's sleep state:

    - `sleep-failed`, one per member whose last deep-sleep attempt booted it
      and failed (its trees could not be preserved, a secret, its drain): it
      is not tried again for DEEP_SLEEP_RETRY_AFTER, and stays open until a
      sleep of it succeeds;
    - `sleep-diverged`, one per sleeper whose wake found it had run without
      its memory: its wakes are held until `crew disk restore-superseded`.
    """
    out = []
    base = os.path.join(state_dir, "sleep")
    for kind, sub in (("sleep-failed", "failed"), ("sleep-diverged", "diverged")):
        d = os.path.join(base, sub)
        try:
            names = sorted(os.listdir(d))
        except OSError:
            continue
        for box in names:
            try:
                with open(os.path.join(d, box), encoding="utf-8") as f:
                    at, _, rest = f.read().strip().partition(" ")
                at = int(at)
            except (OSError, ValueError):
                continue
            if kind == "sleep-failed":
                what = ("the deep sleep of %s failed: %s — its disk was not restored, and it is not tried "
                        "again until the retry window passes (DEEP_SLEEP_RETRY_AFTER)" % (box, rest or "?"))
                human = False
            else:
                what = ("%s woke from deep sleep having run a duty without its memory; the store's memory is "
                        "kept and held, the box is stopped and its wakes are held. What it ran with is at %s. "
                        "Recover: crew disk restore-superseded %s" % (box, rest or "?", box))
                human = True
            out.append({"kind": kind, "subject": box, "severity": "warn", "what": what,
                        "evidence": {"since": at, "detail": rest}, "human": human})
    return out


def main(argv):
    state = ""
    if len(argv) >= 3 and argv[0] == "findings" and argv[1] == "--state":
        state = argv[2]
    if not state:
        raise SystemExit("usage: disk.py findings --state <dir>")
    try:
        with open(os.path.join(state, "sentinel", "findings.json"), encoding="utf-8") as f:
            was = json.load(f)
    except (OSError, ValueError):
        was = {}
    print(json.dumps(findings(state, None, was), sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
