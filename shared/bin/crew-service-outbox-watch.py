#!/usr/bin/env python3
"""crew-service-outbox-watch.py: a role service's half of the outbox bus (#994).

The host's collector (fleet-floor/server/floor/services.py) runs this through
the one door into a box, AS THE ROLE'S OWN UNIX USER, from a clean environment
and the box's root-owned crew tree:

    box exec --user crew-svc-mechanic-host BOX -- /usr/bin/env -i PATH=/usr/bin:/bin \\
      /usr/bin/python3 -I /opt/crew/shared/bin/crew-service-outbox-watch.py \\
      --dir /var/lib/crew-services/host/mechanic

It speaks crew-outbox-watch.sh's protocol, so the host's bus.serve_stream reads
it unchanged:

  OUT  HELLO crew-service-outbox-watch 1 | MSG <id> <b64> | BIG <id> <bytes>
       | REPLIED <name> | TICK
  IN   ACK <id>            outbox/new/<id> -> outbox/cur/<id>
       REPLY <name> <b64>  written to run/replies/<name>

WHAT IS READ. Only what the role itself wrote, in its own outbox:
  - the service's folder and its `outbox/` are root's (or --owner-uid's) and
    not writable by this user, and `outbox/new/` and `outbox/cur/` are this
    user's 0700 folders. Each is opened once, O_DIRECTORY | O_NOFOLLOW, and
    held, so nothing is ever resolved through a link;
  - each entry of `new/` is opened O_NOFOLLOW (a symlink is never followed:
    a role cannot make this read a file that is not its own message), and
    sent only when it is a regular file owned by this user with one link (a
    hard link to someone else's file is not this user's message). Anything
    else is skipped, and never acked, so it stays where it is for a person.

Replies to a service go to `run/replies/` (the role's own `run/`), written
O_CREAT | O_EXCL | O_NOFOLLOW: the service has no inbox, and the next wake
does not read them. They are for a person, and so the host marks them
delivered.

Stdlib only. Single-threaded: one select() on stdin, a scan of new/ every
POLL_S, a TICK every RESCAN_S.
"""

import base64
import os
import re
import select
import stat
import sys
import time

MAX_BYTES = 65536          # floor/bus.py MAX_BYTES, the host's own number
ID_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._-]{0,120}\Z")
NAME_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")
POLL_S = 1.0
RESCAN_S = 5.0
REEMIT_S = 30.0
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC


class Refused(Exception):
    pass


def _env_float(name, default):
    try:
        return float(os.environ.get(name, "") or default)
    except ValueError:
        return default


def open_dir(parent_fd, name, owner, mode=None):
    """Open NAME under PARENT_FD (or the path NAME when PARENT_FD is None),
    never through a link, and check it is owned by OWNER, not writable by
    anyone but its owner, and of MODE when given."""
    try:
        fd = os.open(name, DIR_FLAGS, dir_fd=parent_fd) if parent_fd is not None else os.open(name, DIR_FLAGS)
    except OSError as e:
        raise Refused("%s cannot be opened as a folder (a link, or missing): %s" % (name, e.strerror))
    st = os.fstat(fd)
    if st.st_uid != owner:
        os.close(fd)
        raise Refused("%s is not owned by uid %d" % (name, owner))
    if st.st_mode & 0o022:
        os.close(fd)
        raise Refused("%s is writable by its group or others" % name)
    if mode is not None and stat.S_IMODE(st.st_mode) != mode:
        os.close(fd)
        raise Refused("%s is mode %o, not %o" % (name, stat.S_IMODE(st.st_mode), mode))
    return fd


class Watch:
    def __init__(self, sdir, owner_uid, out=None):
        self.me = os.geteuid()
        if self.me == 0:
            raise Refused("a service's outbox is read as the role's own user, never as root")
        self.out = out or sys.stdout
        top = open_dir(None, sdir, owner_uid)
        if os.access(sdir, os.W_OK):
            raise Refused("%s is writable by this user" % sdir)
        box = open_dir(top, "outbox", owner_uid)
        self.new = open_dir(box, "new", self.me, 0o700)
        self.cur = open_dir(box, "cur", self.me, 0o700)
        run = open_dir(top, "run", self.me, 0o700)
        try:
            os.mkdir("replies", 0o700, dir_fd=run)
        except FileExistsError:
            pass
        self.replies = open_dir(run, "replies", self.me, 0o700)
        for fd in (top, box, run):
            os.close(fd)
        self.sent = {}

    def say(self, line):
        self.out.write(line + "\n")
        self.out.flush()

    def read_message(self, name):
        """(bytes, None) | (None, size past the cap) | None to skip."""
        try:
            fd = os.open(name, FILE_FLAGS, dir_fd=self.new)
        except OSError:
            return None        # a symlink (ELOOP), or acked between listing and reading
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_uid != self.me or st.st_nlink != 1:
                return None
            if st.st_size > MAX_BYTES:
                return None, st.st_size
            chunks, left = [], MAX_BYTES + 1
            while left > 0:
                b = os.read(fd, left)
                if not b:
                    break
                chunks.append(b)
                left -= len(b)
            data = b"".join(chunks)
            if len(data) > MAX_BYTES:
                return None, len(data)
            return data, None
        finally:
            os.close(fd)

    def scan(self, now):
        try:
            names = sorted(os.listdir(self.new))
        except OSError:
            return
        for name in names:
            if not ID_RE.match(name):
                continue
            if now - self.sent.get(name, -REEMIT_S) < REEMIT_S:
                continue
            got = self.read_message(name)
            if got is None:
                continue
            data, big = got
            if big is not None:
                self.say("BIG %s %d" % (name, big))
            else:
                self.say("MSG %s %s" % (name, base64.b64encode(data).decode("ascii")))
            self.sent[name] = now
        live = set(names)
        for k in [k for k in self.sent if k not in live]:
            del self.sent[k]

    def ack(self, name):
        if not ID_RE.match(name):
            return
        try:
            os.rename(name, name, src_dir_fd=self.new, dst_dir_fd=self.cur)
        except OSError:
            pass
        self.sent.pop(name, None)

    def reply(self, name, b64):
        if not NAME_RE.match(name):
            return
        try:
            body = base64.b64decode(b64, validate=True)
        except ValueError:
            return
        try:
            fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600,
                         dir_fd=self.replies)
        except FileExistsError:
            fd = None              # delivered before: say so again, write nothing
        except OSError:
            return
        if fd is not None:
            try:
                os.write(fd, body)
            finally:
                os.close(fd)
        self.say("REPLIED %s" % name)

    def loop(self, inp=None):
        inp = inp or sys.stdin.buffer
        fd = inp.fileno()
        buf = b""
        poll = _env_float("CREW_BUS_POLL_S", POLL_S)
        rescan = _env_float("CREW_BUS_RESCAN_S", RESCAN_S)
        self.say("HELLO crew-service-outbox-watch 1")
        last_tick = 0.0
        while True:
            now = time.time()
            self.scan(now)
            if now - last_tick >= rescan:
                self.say("TICK")
                last_tick = now
            ready, _, _ = select.select([fd], [], [], poll)
            if not ready:
                continue
            chunk = os.read(fd, 65536)
            if not chunk:
                return 0
            buf += chunk
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                line = raw.decode("ascii", errors="replace")
                if line.startswith("ACK "):
                    self.ack(line[4:])
                elif line.startswith("REPLY "):
                    parts = line.split(" ", 2)
                    if len(parts) == 3:
                        self.reply(parts[1], parts[2])
            if len(buf) > 1 << 20:
                return 1           # no line from the host is this long


def main(argv):
    sdir, owner = None, 0
    args = list(argv)
    while args:
        a = args.pop(0)
        if a == "--dir" and args:
            sdir = args.pop(0)
        elif a == "--owner-uid" and args and args[0].isdigit():
            owner = int(args.pop(0))
        else:
            print("usage: crew-service-outbox-watch.py --dir SERVICE_DIR [--owner-uid N]", file=sys.stderr)
            return 2
    if not sdir or not os.path.isabs(sdir):
        print("crew-service-outbox-watch: --dir must be an absolute path", file=sys.stderr)
        return 2
    try:
        w = Watch(sdir, owner)
    except Refused as e:
        print("crew-service-outbox-watch: refusing: %s" % e, file=sys.stderr)
        return 1
    try:
        return w.loop()
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
