"""The host copy's feeds, as the sentinel reads them (#1024).

shared/lib/host/mirror.sh keeps, beside each fleet's copy of a repository,
`<copy>.unfed/<box>`: `<feeds in a row that failed> <epoch of the first>`,
removed on a feed that lands. A box's checkouts read only its replica while
its fleet reads through the host (HOST_MIRROR=1) and never fall back to
GitHub, so a box the host cannot feed waits — UNFED_TRIES failed feeds in a
row is a finding that needs a human (`mirror-unfed:<box>`), in Needs you.

Stdlib only, like the rest of the floor.
"""

import glob
import os
import time

UNFED_TRIES = 6


def findings(state_dir, fleets, now=None):
    """[{kind, subject, fleet, severity, what, evidence, human}] for every
    box of FLEETS ({id: dir}) left unfed UNFED_TRIES feeds in a row."""
    now = now or time.time()
    out = []
    for fleet in sorted(fleets):
        base = os.path.join(state_dir, "mirrors", fleet)
        for f in sorted(glob.glob(os.path.join(base, "*", "*.git.unfed", "*"))):
            try:
                with open(f, encoding="utf-8") as fh:
                    words = fh.read().split()
                n, since = int(words[0]), int(words[1])
            except (OSError, ValueError, IndexError):
                continue
            if n < UNFED_TRIES:
                continue
            box = os.path.basename(f)
            copy = os.path.dirname(f)[:-len(".git.unfed")]
            repo = "%s/%s" % (os.path.basename(os.path.dirname(copy)), os.path.basename(copy))
            out.append({"kind": "mirror-unfed", "subject": "%s/%s" % (box, repo), "fleet": fleet,
                        "severity": "warn", "human": True,
                        "what": "the host could not feed %s's replica of %s %d times in a row (since %s): its "
                                "checkouts wait and never read GitHub — see crew mirror status, then "
                                "crew mirror feed --force %s" % (
                                    box, repo, n, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(since)), box),
                        "evidence": {"box": box, "repo": repo, "failed": n, "since": since,
                                     "for_s": max(0, int(now - since))}})
    return out
