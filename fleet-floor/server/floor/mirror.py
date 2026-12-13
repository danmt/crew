"""The host copy's feeds, as the sentinel reads them (#1024).

shared/lib/host/mirror.sh keeps, beside each fleet's copy of a repository,
`<copy>.unfed/<box>`: `<feeds in a row that failed> <epoch of the first>`,
removed on a feed that lands. A box's checkouts read only its replica while
its fleet reads through the host (HOST_MIRROR=1) and never fall back to
GitHub, so a box the host cannot feed waits — UNFED_TRIES failed feeds in a
row is a finding that needs a human (`mirror-unfed:<box>`), in Needs you.
So, at once, is `<copy>.overbudget/<box>` (`<epoch> <bytes sent> <cap> <n>`,
read only within BYTES_WINDOW_S of its epoch):
the box was sent all the bytes it may be sent of the copy in a day, and is
not fed again until that passes or `crew mirror feed --force <box>`.
And so is `<fleet>/boxes/<box>.overtime` (`<windows in a row> <since>
<window>`) once TIME_WINDOWS: the box's own execs used all the time it may
use (mirror.sh's MIRROR_BOX_TIME_S an hour) that many hours in a row, read
only while its last window is this one or the one before.

Stdlib only, like the rest of the floor.
"""

import glob
import os
import time

UNFED_TRIES = 6
# mirror.sh's MIRROR_BYTES_WINDOW_S: an over-budget reason older is stale.
BYTES_WINDOW_S = 86400
# mirror.sh's MIRROR_TIME_WINDOWS and MIRROR_TIME_WINDOW_S.
TIME_WINDOWS = 3
TIME_WINDOW_S = 3600


def findings(state_dir, fleets, now=None):
    """[{kind, subject, fleet, severity, what, evidence, human}] for every
    box of FLEETS ({id: dir}) left unfed UNFED_TRIES feeds in a row, or past
    its byte budget (one finding a box and repository, the budget's first),
    or past its time (one finding a box)."""
    now = now or time.time()
    out = []
    for fleet in sorted(fleets):
        base = os.path.join(state_dir, "mirrors", fleet)
        over = set()
        for f in sorted(glob.glob(os.path.join(base, "boxes", "*.overtime"))):
            try:
                with open(f, encoding="utf-8") as fh:
                    words = fh.read().split()
                n, since, window = int(words[0]), int(words[1]), int(words[2])
            except (OSError, ValueError, IndexError):
                continue
            if n < TIME_WINDOWS or window < int(now // TIME_WINDOW_S) - 1:
                continue            # not yet, or a window since was not over: stale
            box = os.path.basename(f)[:-len(".overtime")]
            out.append({"kind": "mirror-unfed", "subject": box, "fleet": fleet,
                        "severity": "warn", "human": True,
                        "what": "%s's execs used all the time they may (an hour's allowance) %d hours in a row: "
                                "the host stopped feeding it (a box that answers slowly or stalls); its checkouts "
                                "wait and never read GitHub — look at the box, then crew mirror feed --force %s" % (
                                    box, n, box),
                        "evidence": {"box": box, "reason": "time", "windows": n, "since": since,
                                     "for_s": max(0, int(now - since))}})
        for f in sorted(glob.glob(os.path.join(base, "*", "*.git.overbudget", "*"))):
            try:
                with open(f, encoding="utf-8") as fh:
                    words = fh.read().split()
                at, sent, cap = int(words[0]), int(words[1]), int(words[2])
            except (OSError, ValueError, IndexError):
                continue
            if now - at > BYTES_WINDOW_S:
                continue            # past the window it was refused in: stale
            box = os.path.basename(f)
            copy = os.path.dirname(f)[:-len(".git.overbudget")]
            repo = "%s/%s" % (os.path.basename(os.path.dirname(copy)), os.path.basename(copy))
            over.add((box, repo))
            out.append({"kind": "mirror-unfed", "subject": "%s/%s" % (box, repo), "fleet": fleet,
                        "severity": "warn", "human": True,
                        "what": "%s was sent %d bytes of %s in a day, all it may be (%d): the host stopped "
                                "feeding it (a box that keeps asking for the repository again); its checkouts "
                                "wait and never read GitHub — look at the box, then crew mirror feed --force %s" % (
                                    box, sent, repo, cap, box),
                        "evidence": {"box": box, "repo": repo, "reason": "bytes", "sent": sent, "cap": cap,
                                     "since": at, "for_s": max(0, int(now - at))}})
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
            if (box, repo) in over:
                continue
            out.append({"kind": "mirror-unfed", "subject": "%s/%s" % (box, repo), "fleet": fleet,
                        "severity": "warn", "human": True,
                        "what": "the host could not feed %s's replica of %s %d times in a row (since %s): its "
                                "checkouts wait and never read GitHub — see crew mirror status, then "
                                "crew mirror feed --force %s" % (
                                    box, repo, n, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(since)), box),
                        "evidence": {"box": box, "repo": repo, "failed": n, "since": since,
                                     "for_s": max(0, int(now - since))}})
    return out
