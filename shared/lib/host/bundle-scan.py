#!/usr/bin/env python3
"""shared/lib/host/bundle-scan.py — a box's bundle, read before git reads it
(#1024 PR 2, review round 1: C1, the delta bomb).

    bundle-scan.py BUNDLE MAX_OBJECT MAX_TOTAL MAX_OBJECTS

Run by push-recv.sh (the host), never by a box. A pack's object headers and
each delta's own header say how big every object is once git expands it; a
16 KiB delta can say 4 GiB, and git's index-pack builds it in memory. This
reads every object's header and inflates every zlib stream (its output
counted and dropped, never held), and refuses:

  - an object (a whole one, or a delta's target) past MAX_OBJECT bytes;
  - a pack whose objects, expanded, add up past MAX_TOTAL bytes;
  - a pack of more than MAX_OBJECTS objects;
  - a stream that inflates to more than its header says (a zlib bomb);
  - anything malformed: not a pack, truncated, trailing bytes, a bad
    checksum.

Exit 0: the pack is within every cap. Exit 1: past a cap (push-recv.sh says
`refused size`). Exit 2: malformed (`refused bundle`). The reason, one line
of printable ASCII, on stdout. Memory: a megabyte or two, whatever the pack.
"""

import hashlib
import struct
import sys
import zlib

CHUNK = 1 << 20


class Size(Exception):
    pass


class Bad(Exception):
    pass


class Reader:
    def __init__(self, f):
        self.f, self.buf, self.pos = f, b"", 0

    def some(self):
        """The next bytes of the file (consumed), b"" at its end."""
        if self.buf:
            b, self.buf = self.buf, b""
        else:
            b = self.f.read(CHUNK)
        self.pos += len(b)
        return b

    def unread(self, b):
        if b:
            self.buf = b + self.buf
            self.pos -= len(b)

    def exact(self, n):
        out = b""
        while len(out) < n:
            b = self.some()
            if not b:
                raise Bad("the pack is truncated")
            out += b
        self.unread(out[n:])
        return out[:n]

    def byte(self):
        return self.exact(1)[0]


def mib(n):
    return "%d MiB" % (n >> 20) if n >= 1 << 20 else "%d bytes" % n


def varint(head, at):
    """A delta header's size: 7 bits a byte, least significant first."""
    n = shift = 0
    while True:
        if at >= len(head) or shift > 63:
            raise Bad("a delta's header is malformed")
        c = head[at]
        at += 1
        n |= (c & 0x7F) << shift
        shift += 7
        if not c & 0x80:
            return n, at


def inflate(r, size):
    """Inflate one object's stream, at most SIZE bytes out; its first 32."""
    d, out, head = zlib.decompressobj(), 0, b""
    while not d.eof:
        data = r.some()
        if not data:
            raise Bad("the pack is truncated")
        while data and not d.eof:
            try:
                o = d.decompress(data, CHUNK)
            except zlib.error:
                raise Bad("an object's data is not zlib")
            out += len(o)
            if len(head) < 32:
                head += o[:32 - len(head)]
            if out > size:
                raise Bad("an object inflates past the size its header gives")
            data = d.unconsumed_tail
        if d.eof:
            r.unread(d.unused_data)
    if out != size:
        raise Bad("an object inflates to less than the size its header gives")
    return head


def scan(path, max_object, max_total, max_objects):
    with open(path, "rb") as f:
        r = Reader(f)
        first = r.exact(16)
        if first not in (b"# v2 git bundle\n", b"# v3 git bundle\n"):
            raise Bad("not a git bundle")
        # The header: lines up to the first empty one.
        n = 0
        while True:
            line = b""
            while not line.endswith(b"\n"):
                line += r.exact(1)
                if len(line) > 4096:
                    raise Bad("a bundle header line is too long")
            n += 1
            if n > 30000:
                raise Bad("the bundle header is too long")
            if line == b"\n":
                break
        start = r.pos
        hdr = r.exact(12)
        if hdr[:4] != b"PACK":
            raise Bad("the bundle holds no pack")
        version, count = struct.unpack(">II", hdr[4:])
        if version not in (2, 3):
            raise Bad("pack version %d" % version)
        if count > max_objects:
            raise Size("the pack holds %d objects, past the %d a push may send" % (count, max_objects))
        total = 0
        for _ in range(count):
            c = r.byte()
            typ, size, shift = (c >> 4) & 7, c & 15, 4
            while c & 0x80:
                c = r.byte()
                size |= (c & 0x7F) << shift
                shift += 7
                if shift > 70:
                    raise Bad("an object header is malformed")
            if typ in (1, 2, 3, 4):
                if size > max_object:
                    raise Size("an object is %s once expanded, past the %s one object may be"
                               % (mib(size), mib(max_object)))
                inflate(r, size)
                target = size
            elif typ in (6, 7):
                if typ == 6:
                    c, k = r.byte(), 0
                    while c & 0x80:
                        c, k = r.byte(), k + 1
                        if k > 10:
                            raise Bad("a delta's offset is malformed")
                else:
                    r.exact(20)
                if size > max_object:
                    raise Size("a delta is %s, past the %s one object may be" % (mib(size), mib(max_object)))
                head = inflate(r, size)
                _, at = varint(head, 0)
                target, _ = varint(head, at)
                if target > max_object:
                    raise Size("an object is %s once its delta is applied, past the %s one object may be"
                               % (mib(target), mib(max_object)))
            else:
                raise Bad("an object of type %d" % typ)
            total += target
            if total > max_total:
                raise Size("the pack's objects come to more than %s once expanded, the most a push may send"
                           % mib(max_total))
        end = r.pos
        trailer = r.exact(20)
        if r.some():
            raise Bad("bytes after the pack")
        # The checksum: a second read of the pack's bytes, in chunks.
        h = hashlib.sha1()
        f.seek(start)
        left = end - start
        while left > 0:
            b = f.read(min(CHUNK, left))
            if not b:
                raise Bad("the pack is truncated")
            h.update(b)
            left -= len(b)
        if h.digest() != trailer:
            raise Bad("the pack's checksum does not match")


def main(argv):
    if len(argv) != 5:
        print("bundle-scan.py takes BUNDLE MAX_OBJECT MAX_TOTAL MAX_OBJECTS")
        return 2
    try:
        caps = [int(x) for x in argv[2:]]
        scan(argv[1], *caps)
    except Size as e:
        print(str(e))
        return 1
    except (Bad, ValueError, OSError) as e:
        print(("the bundle is malformed: %s" % e).encode("ascii", "replace").decode())
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
