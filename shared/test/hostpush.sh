#!/usr/bin/env bash
# shared/test/hostpush.sh — a member's pushes and GitHub writes done by the
# host (#1024 PR 2), end to end with no box and no GitHub: "GitHub" is a
# directory of bare repositories (CREW_PUSH_GITHUB), the host's copy a
# mirror clone of one, and gh a stub.
#
# The engine half (fleet-floor/server/floor/hostpush.py and ghwrite.py: the
# forms, the fork resolved as the member, the bundle over the door, each
# write checked as the member, the argv the host builds) is
# fleet-floor/test/hostwrite.py; this suite runs it, then:
#   - shared/lib/host/push-recv.sh on real repositories: a scratch clone and
#     never the copy, the bundle verified (its header, its one head, every
#     prerequisite, every object), the force rule, the secrets gate on
#     exactly what the fork lacks, the ready-PR rule, the lease;
#   - the shim's write parsing (shared/bin/crew-gh.sh --parse);
#   - pushes the whole way round: the REAL `git push fork` through
#     git-remote-crew (shared/bin/crew-push.sh), the REAL crew-post.sh and
#     watcher, the REAL floor/bus.py and hostpush.py, the bundle taken over a
#     local stand-in for the box's door; and the pre-push hook's redirect.
# shellcheck source=shared/test/lib.sh
source "$(dirname "$0")/lib.sh"

TMP="$(mktemp -d)"
trap 'chmod -R u+w "$TMP" 2>/dev/null; rm -rf "$TMP"' EXIT
unset CREW_CONFIG_DIR CREW_EXPECT_OPERATOR_CONFIG
unset CREW_CREDENTIALS_DIR GH_TOKEN GITHUB_TOKEN
export XDG_CONFIG_HOME="$TMP/xdg-empty"
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0
export GIT_AUTHOR_NAME=bot GIT_AUTHOR_EMAIL=bot@example.com GIT_COMMITTER_NAME=bot GIT_COMMITTER_EMAIL=bot@example.com
RECV="$SHARED/lib/host/push-recv.sh"
ZERO=0000000000000000000000000000000000000000

# --- the engine half ----------------------------------------------------------
if out="$(python3 "$ROOT/fleet-floor/test/hostwrite.py" 2>&1)"; then r=ok; else r=FAILED; printf '%s\n' "$out" | grep '^FAIL'; fi
t engine-suite ok "$r"
t engine-suite-ran-its-assertions 1 "$(grep -c '^hostwrite: passed [1-9][0-9]*, failed 0$' <<<"$out")"

# --- "GitHub", the host's copy, the box ---------------------------------------
GH="$TMP/github"
git init -q --bare -b main "$GH/acme/app.git"
git init -q -b main "$TMP/seed"
printf 'hello\n' >"$TMP/seed/README"
git -C "$TMP/seed" add README && git -C "$TMP/seed" commit -qm seed && git -C "$TMP/seed" push -q "$GH/acme/app.git" main
git clone -q --bare "$GH/acme/app.git" "$GH/bot-one/app.git"
STATE="$TMP/state"
M="$STATE/mirrors/f1/acme/app.git"
git clone -q --mirror "$GH/acme/app.git" "$M"
mkdir -p "$TMP/ghbin"
cat >"$TMP/ghbin/gh" <<STUB
#!/usr/bin/env bash
printf '%s\n' "\$*" >>"$TMP/gh.log"
case "\$*" in
  *"pr list"*)
    # The lease's test: the fork moves between the host's gate and its push.
    if [ -f "$TMP/race" ]; then
      git --git-dir="$GH/bot-one/app.git" update-ref "refs/heads/\$(cut -d' ' -f1 "$TMP/race")" "\$(cut -d' ' -f2 "$TMP/race")"
      rm -f "$TMP/race"
    fi
    cat "$TMP/prs.json" 2>/dev/null || echo '[]' ;;
  *"repos/bot-one/app") echo '{"fork":true,"full_name":"bot-one/app","default_branch":"main","owner":{"login":"bot-one"},"parent":{"full_name":"acme/app"}}' ;;
  *) echo '{}' ;;
esac
STUB
chmod +x "$TMP/ghbin/gh"
BOX="$TMP/box"
git clone -q "$GH/acme/app.git" "$BOX"
git -C "$BOX" remote add fork "$GH/bot-one/app.git"
git -C "$BOX" fetch -q fork
fork_sha() { git --git-dir="$GH/bot-one/app.git" rev-parse -q --verify "refs/heads/$1" 2>/dev/null || echo none; }
mirror_state() { git -C "$M" for-each-ref --format='%(objectname) %(refname)'; find "$M/objects" -type f | sort | md5sum; }

# bundle SHA [EXCLUDE…] — what crew-push.sh sends: refs/crew-push/<nonce> at
# SHA, less what the box's origin and fork tracking refs hold.
NONCE=0123456789abcdef0123456789abcdef
bundle() {
  local sha="$1"; shift
  git -C "$BOX" update-ref "refs/crew-push/$NONCE" "$sha"
  { echo "refs/crew-push/$NONCE"; git -C "$BOX" for-each-ref --format='^%(objectname)' refs/remotes/origin/ refs/remotes/fork/; printf '%s\n' "$@"; } \
    | git -C "$BOX" bundle create -q "$TMP/in.bundle" --stdin 2>/dev/null
  git -C "$BOX" update-ref -d "refs/crew-push/$NONCE"
}
# recv BRANCH HEAD [BASE] [FORCE] — push-recv.sh's verdict on $TMP/in.bundle.
recv() {
  local w; w="$(mktemp -d "$TMP/work.XXXXXX")"
  cp "$TMP/in.bundle" "$w/in.bundle" 2>/dev/null || : >"$w/in.bundle"
  PATH="$TMP/ghbin:$PATH" CREW_PUSH_GITHUB="$GH" CREW_PUSH_TOKEN=tok GH_TOKEN=tok READY_PUSH_RECHECK_SECONDS=0 \
    bash "$RECV" "$M" "$w" "$w/in.bundle" b1 "m$RANDOM" acme/app bot-one/app main "$1" "$2" "${3:--}" "${4:-0}" \
      "$(stat -c %s "$w/in.bundle")" 2>"$TMP/recv.err" | tail -1
  cp "$w/recv.err" "$TMP/host.err" 2>/dev/null || : >"$TMP/host.err" # the host's own log of the run
  rm -rf "$w"
}
commit() { # FILE TEXT — one commit in the box, its sha
  printf '%s\n' "$2" >"$BOX/$1"; git -C "$BOX" add -A && git -C "$BOX" commit -qm "${3:-change $1}"; git -C "$BOX" rev-parse HEAD
}

# --- push-recv.sh ---------------------------------------------------------------
before="$(mirror_state)"
git -C "$BOX" checkout -qb fix-1
c1="$(commit a.txt one)"
bundle "$c1"
t recv-new-branch "pushed $c1" "$(recv fix-1 "$c1")"
t recv-new-branch-on-fork "$c1" "$(fork_sha fix-1)"
c2="$(commit a.txt two)"
bundle "$c2"
t recv-fast-forward "pushed $c2" "$(recv fix-1 "$c2")"
t recv-same-head-again "pushed $c2" "$(recv fix-1 "$c2")"
git -C "$BOX" fetch -q fork
# A rewritten head: only with force, and then only on the base the box saw.
git -C "$BOX" reset -q --hard HEAD~1
c3="$(commit a.txt three)"
bundle "$c3"
t recv-non-ff-refused "refused non-fast-forward" "$(recv fix-1 "$c3" | cut -d: -f1)"
t recv-non-ff-wrong-base-refused "refused stale" "$(recv fix-1 "$c3" "$c1" 1 | cut -d: -f1)"
t recv-non-ff-forced "pushed $c3" "$(recv fix-1 "$c3" "$c2" 1)"
t recv-forced-on-fork "$c3" "$(fork_sha fix-1)"
# A lease holds on a forced fast-forward too, and the zero id says "absent".
c3b="$(commit a.txt three-b)"
bundle "$c3b"
t recv-ff-forced-lease-held "refused stale" "$(recv fix-1 "$c3b" "$c1" 1 | cut -d: -f1)"
t recv-lease-absent-but-there "refused stale" "$(recv fix-1 "$c3b" "$ZERO" 1 | cut -d: -f1)"
t recv-lease-absent-and-absent "pushed $c3b" "$(recv fix-new "$c3b" "$ZERO" 1)"
t recv-ff-forced-lease-right "pushed $c3b" "$(recv fix-1 "$c3b" "$c3" 1)"
git -C "$BOX" fetch -q fork
t recv-default-branch-refused "refused branch" "$(recv main "$c3" | cut -d: -f1)"
t recv-bad-branch-refused "refused branch" "$(recv 'a..b' "$c3" | cut -d: -f1)"
t recv-flag-branch-refused "refused branch" "$(recv '--upload-pack=x' "$c3" | cut -d: -f1)"
# A secret: refused by name, never said; the fork untouched.
git -C "$BOX" checkout -qb leak
commit config.txt "token=ghp_$(printf 'Ab1%.0s' {1..12})" >/dev/null
s2="$(commit config.txt "token=removed")"
bundle "$s2"
out="$(recv leak "$s2")"
t recv-secret-in-history-refused "refused secrets" "$(cut -d: -f1 <<<"$out")"
t recv-secret-never-said 0 "$(grep -c 'ghp_' <<<"$out")"
t recv-secret-names-where "yes" "$(grep -q 'config.txt' <<<"$out" && echo yes || echo "no: $out")"
t recv-secret-not-on-fork none "$(fork_sha leak)"
git -C "$BOX" checkout -q fix-1
git -C "$BOX" branch -qD leak
# The bundle is read, never trusted.
c4="$(commit b.txt four)"
bundle "$c4"
t recv-head-mismatch-refused "refused bundle" "$(recv fix-1 "$c2" | cut -d: -f1)"
t recv-head-mismatch-said-at-the-header yes "$(recv fix-1 "$c2" | grep -q "the bundle's head is not $c2" && echo yes || echo no)"
# A head that names a tag, not a commit: the header agrees, the quarantine does not.
git -C "$BOX" tag -a -m t qtag "$c4"
tagsha="$(git -C "$BOX" rev-parse qtag)"
git -C "$BOX" update-ref "refs/crew-push/$NONCE" "$tagsha"
git -C "$BOX" bundle create -q "$TMP/in.bundle" "refs/crew-push/$NONCE" "^$c3" 2>/dev/null
git -C "$BOX" update-ref -d "refs/crew-push/$NONCE"; git -C "$BOX" tag -d qtag >/dev/null
out="$(recv fix-1 "$tagsha")"
t recv-head-a-tag-refused "refused bundle" "$(cut -d: -f1 <<<"$out")"
t recv-head-a-tag-said-at-the-quarantine yes "$(grep -q 'quarantined head is not commit' <<<"$out" && echo yes || echo "no: $out")"
# Two heads, both of the push's own name: still one push, one head.
N2=fedcba9876543210fedcba9876543210
git -C "$BOX" update-ref "refs/crew-push/$NONCE" "$c4"; git -C "$BOX" update-ref "refs/crew-push/$N2" "$c4"
git -C "$BOX" bundle create -q "$TMP/in.bundle" "refs/crew-push/$NONCE" "refs/crew-push/$N2" "^$c3" 2>/dev/null
git -C "$BOX" update-ref -d "refs/crew-push/$NONCE"; git -C "$BOX" update-ref -d "refs/crew-push/$N2"
out="$(recv fix-1 "$c4")"
t recv-two-own-heads-refused "refused bundle" "$(cut -d: -f1 <<<"$out")"
t recv-two-own-heads-said yes "$(grep -q '2 heads, not one' <<<"$out" && echo yes || echo "no: $out")"
# A capability this host does not take: a filtered bundle.
bundle "$c4"
{ printf '# v3 git bundle\n@filter=blob:none\n'; tail -c +17 "$TMP/in.bundle"; } >"$TMP/cut" && mv "$TMP/cut" "$TMP/in.bundle"
out="$(recv fix-1 "$c4")"
t recv-filter-refused "refused bundle" "$(cut -d: -f1 <<<"$out")"
t recv-filter-said yes "$(grep -q 'declares @filter' <<<"$out" && echo yes || echo "no: $out")"
git -C "$BOX" update-ref refs/heads/extra "$c4"
git -C "$BOX" update-ref "refs/crew-push/$NONCE" "$c4"
git -C "$BOX" bundle create -q "$TMP/in.bundle" "refs/crew-push/$NONCE" refs/heads/extra "^$c3" 2>/dev/null
git -C "$BOX" update-ref -d "refs/crew-push/$NONCE"; git -C "$BOX" branch -qD extra
t recv-two-heads-refused "refused bundle" "$(recv fix-1 "$c4" | cut -d: -f1)"
git -C "$BOX" update-ref "refs/heads/$NONCE" "$c4"
git -C "$BOX" bundle create -q "$TMP/in.bundle" "refs/heads/$NONCE" "^$c3" 2>/dev/null
git -C "$BOX" branch -qD "$NONCE"
t recv-other-ref-name-refused "refused bundle" "$(recv fix-1 "$c4" | cut -d: -f1)"
bundle "$c4"
head -c "$(( $(stat -c %s "$TMP/in.bundle") - 20 ))" "$TMP/in.bundle" >"$TMP/cut" && mv "$TMP/cut" "$TMP/in.bundle"
t recv-truncated-refused "refused bundle" "$(recv fix-1 "$c4" | cut -d: -f1)"
printf 'not a bundle\n' >"$TMP/in.bundle"
t recv-not-a-bundle-refused "refused bundle" "$(recv fix-1 "$c4" | cut -d: -f1)"
# A box that leaves out a commit neither the copy nor the fork holds.
c5="$(commit b.txt five)"
bundle "$c5" "^$c4"
t recv-missing-prerequisite-refused "refused bundle" "$(recv fix-1 "$c5" | cut -d: -f1)"
t recv-missing-prerequisite-says-resend yes "$(recv fix-1 "$c5" | grep -q 'needs commits' && echo yes || echo no)"
bundle "$c5"
t recv-whole-delta-pushed "pushed $c5" "$(recv fix-1 "$c5")"
# Nothing sent: only a head the copy or the fork already holds.
rm -f "$TMP/in.bundle"
t recv-empty-known-head "pushed $c5" "$(recv fix-2 "$c5")"
t recv-empty-unknown-head-refused "refused bundle" "$(recv fix-3 "$(printf 'c%.0s' {1..40})" | cut -d: -f1)"
# The ready-PR rule, as the member reads it.
git -C "$BOX" fetch -q fork
c6="$(commit b.txt six)"
bundle "$c6"
printf '[{"number":12,"isDraft":false,"headRepository":{"name":"app"},"headRepositoryOwner":{"login":"bot-one"}}]\n' >"$TMP/prs.json"
out="$(recv fix-1 "$c6")"
t recv-ready-pr-refused "refused ready" "$(cut -d: -f1 <<<"$out")"
t recv-ready-pr-names-it yes "$(grep -q 'acme/app#12 is READY' <<<"$out" && echo yes || echo "no: $out")"
t recv-ready-asked-as-member yes "$(grep -q 'pr list -R acme/app --state open --head fix-1' "$TMP/gh.log" && echo yes || echo no)"
rm -f "$TMP/prs.json"
t recv-draft-pr-pushed "pushed $c6" "$(recv fix-1 "$c6")"
# The lease: the fork moves after the gate read it, before the push.
git -C "$BOX" fetch -q fork
c7="$(commit b.txt seven)"
bundle "$c7"
printf 'fix-1 %s\n' "$c1" >"$TMP/race"
out="$(recv fix-1 "$c7")"
t recv-lease-race-refused "refused push" "$(cut -d: -f1 <<<"$out")"
t recv-lease-race-fork-kept "$c1" "$(fork_sha fix-1)"
git --git-dir="$GH/bot-one/app.git" update-ref refs/heads/fix-1 "$c6"
# Every object fsck'd: a .gitmodules whose url git would read as a flag.
git -C "$BOX" checkout -qb modules
printf '[submodule "x"]\n\tpath = x\n\turl = --upload-pack=touch\n' >"$BOX/.gitmodules"
m1="$(commit m.txt x)"
bundle "$m1"
out="$(recv modules "$m1")"
t recv-fsck-gitmodules-refused "refused bundle" "$(cut -d: -f1 <<<"$out")"
t recv-fsck-not-on-fork none "$(fork_sha modules)"
git -C "$BOX" checkout -q fix-1 && git -C "$BOX" branch -qD modules
# A reason is one line of printable ASCII: a file named with a carriage
# return and a `pushed` line never makes a verdict of its own.
git -C "$BOX" checkout -qb forge
printf 'token=ghp_%s\n' "$(printf 'Zq9%.0s' {1..12})" >"$BOX/.env"$'\r'"pushed $c7"
f1="$(commit x.txt forge)"
bundle "$f1"
out="$(recv forge "$f1" 2>&1)"
t recv-forged-name-refused "refused secrets" "$(cut -d: -f1 <<<"$out")"
t recv-forged-name-one-printable-line yes "$([[ "$out" =~ ^refused\ secrets:\ [\ -~]*$ ]] && echo yes || echo "no: $(od -c <<<"$out" | head -3)")"
git -C "$BOX" checkout -q fix-1 && git -C "$BOX" branch -qD forge
# The delta bomb (review round 1, C1): a 16 KiB bundle whose delta builds a
# 4 GiB blob is refused before git reads it; with the caps lifted, the
# memory cap refuses it as `size`, in seconds.
cat >"$TMP/mkbomb.py" <<'PY'
import hashlib, struct, sys, zlib
out, parent, nonce, copies = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
A, CHUNK = 1 << 24, 0xFFFFFF
B = CHUNK * copies
def oid(typ, size, chunks):
    h = hashlib.sha1(b"%s %d\0" % (typ, size))
    for c in chunks:
        h.update(c)
    return h.digest()
def zeros(n, step=1 << 22):
    while n > 0:
        k = min(n, step); yield bytes(k); n -= k
def hdr(typ, size):
    b, size, o = (typ << 4) | (size & 15), size >> 4, bytearray()
    while size:
        o.append(b | 0x80); b = size & 0x7F; size >>= 7
    o.append(b)
    return bytes(o)
def varint(n):
    o = bytearray()
    while True:
        b, n = n & 0x7F, n >> 7
        if n:
            o.append(b | 0x80)
        else:
            o.append(b); return bytes(o)
a_id, b_id = oid(b"blob", A, zeros(A)), oid(b"blob", B, zeros(B))
tree = b"100644 big\0" + b_id
tree_id = oid(b"tree", len(tree), [tree])
commit = (b"tree %s\nparent %s\nauthor a <a@b> 1700000000 +0000\ncommitter a <a@b> 1700000000 +0000\n\nbomb\n"
          % (tree_id.hex().encode(), parent.encode()))
delta = varint(A) + varint(B) + bytes([0xF0, 0xFF, 0xFF, 0xFF]) * copies
z = zlib.compressobj(9)
pack = bytearray(b"PACK" + struct.pack(">II", 2, 4))
pack += hdr(3, A) + b"".join(z.compress(c) for c in zeros(A)) + z.flush()
pack += hdr(7, len(delta)) + a_id + zlib.compress(delta, 9)
pack += hdr(2, len(tree)) + zlib.compress(tree, 9) + hdr(1, len(commit)) + zlib.compress(commit, 9)
pack += hashlib.sha1(pack).digest()
cid = oid(b"commit", len(commit), [commit]).hex()
with open(out, "wb") as f:
    f.write(b"# v2 git bundle\n%s refs/crew-push/%s\n\n" % (cid.encode(), nonce.encode()))
    f.write(pack)
print(cid)
PY
seed="$(git -C "$TMP/seed" rev-parse HEAD)"
bh="$(python3 "$TMP/mkbomb.py" "$TMP/in.bundle" "$seed" "$NONCE" 256)"
t recv-bomb-is-small yes "$([ "$(stat -c %s "$TMP/in.bundle")" -lt 65536 ] && echo yes || echo no)"
SECONDS=0
out="$(recv fix-bomb "$bh")"
t recv-delta-bomb-refused "refused size" "$(cut -d: -f1 <<<"$out")"
t recv-delta-bomb-said yes "$(grep -q 'once its delta is applied, past the 100 MiB' <<<"$out" && echo yes || echo "no: $out")"
t recv-delta-bomb-quick yes "$([ "$SECONDS" -lt 30 ] && echo yes || echo "no: ${SECONDS}s")"
t recv-delta-bomb-not-on-fork none "$(fork_sha fix-bomb)"
bh="$(python3 "$TMP/mkbomb.py" "$TMP/in.bundle" "$seed" "$NONCE" 32)"
SECONDS=0
out="$(CREW_PUSH_MAX_OBJECT=999999999999 CREW_PUSH_MAX_EXPANDED=999999999999 CREW_PUSH_MEM_MB=300 recv fix-bomb "$bh")"
t recv-memory-cap-is-size "refused size" "$(cut -d: -f1 <<<"$out")"
t recv-memory-cap-said yes "$(grep -q 'memory the host gives it (300 MiB)' <<<"$out" && echo yes || echo "no: $out")"
t recv-memory-cap-quick yes "$([ "$SECONDS" -lt 60 ] && echo yes || echo "no: ${SECONDS}s")"
t recv-memory-cap-not-on-fork none "$(fork_sha fix-bomb)"
# A whole object past the cap, and all of them past theirs.
git -C "$BOX" checkout -qb big
head -c 2000000 /dev/urandom >"$BOX/big.bin"
g1="$(commit x.txt big)"
bundle "$g1"
out="$(CREW_PUSH_MAX_OBJECT=1048576 recv big "$g1")"
t recv-object-cap "refused size" "$(cut -d: -f1 <<<"$out")"
out="$(CREW_PUSH_MAX_EXPANDED=1048576 recv big "$g1")"
t recv-expanded-cap "refused size" "$(cut -d: -f1 <<<"$out")"
t recv-within-caps "pushed $g1" "$(recv big "$g1")"
git -C "$BOX" checkout -q fix-1 && git -C "$BOX" branch -qD big

# --- review round 2 ---
# M-C: only the pushed branch of the fork is fetched; another branch's
# objects never reach the scratch.
git -C "$BOX" checkout -qb other-big "$c1"
head -c 3000000 /dev/urandom >"$BOX/other.bin"
ob="$(git -C "$BOX" hash-object other.bin 2>/dev/null || git -C "$BOX" hash-object "$BOX/other.bin")"
commit x.txt other-big >/dev/null
git -C "$BOX" push -q "$GH/bot-one/app.git" other-big
git -C "$BOX" checkout -q fix-1 && git -C "$BOX" branch -qD other-big
git -C "$BOX" fetch -q fork
c8="$(commit b.txt eight)"
bundle "$c8"
w="$(mktemp -d "$TMP/work.XXXXXX")"; cp "$TMP/in.bundle" "$w/in.bundle"
out="$(PATH="$TMP/ghbin:$PATH" CREW_PUSH_GITHUB="$GH" CREW_PUSH_TOKEN=tok GH_TOKEN=tok READY_PUSH_RECHECK_SECONDS=0 \
  bash "$RECV" "$M" "$w" "$w/in.bundle" b1 m-c acme/app bot-one/app main fix-1 "$c8" - 0 "$(stat -c %s "$w/in.bundle")" 2>/dev/null | tail -1)"
t recv-one-fork-branch-pushed "pushed $c8" "$out"
t recv-other-fork-branch-never-fetched no "$(git -C "$w/r.git" cat-file -e "$ob" 2>/dev/null && echo yes || echo no)"
t recv-fork-tips-listed yes "$(grep -q 'refs/heads/other-big' "$w/fork.tips" && echo yes || echo no)"
rm -rf "$w"
# A prerequisite the copy lacks, inside another branch of the fork (not its
# tip): fetched by id, and READ by the gate, as GitHub would serve that id
# from anywhere in the fork network (round 3, M1). A clean one pushes; one
# that holds a secret is refused, though the fork has it already.
git -C "$BOX" checkout -qb pub "$c1"
p1="$(commit pub.txt "token=ghp_$(printf 'Pq7%.0s' {1..12})")"
commit pub2.txt later >/dev/null
git -C "$BOX" push -q "$GH/bot-one/app.git" pub
git -C "$BOX" checkout -qb on-pub "$p1"
n1="$(commit n.txt clean)"
bundle "$n1" "^$p1"
t recv-prereq-inside-fork-branch-read "refused secrets" "$(recv on-pub "$n1" | cut -d: -f1)"
git -C "$BOX" checkout -qb clean-pub "$c1"
q1="$(commit q.txt clean)"
commit q2.txt later >/dev/null
git -C "$BOX" push -q "$GH/bot-one/app.git" clean-pub
git -C "$BOX" checkout -qb on-clean "$q1"
n2="$(commit n.txt clean)"
bundle "$n2" "^$q1"
t recv-prereq-inside-fork-branch-clean "pushed $n2" "$(recv on-clean "$n2")"
# A prerequisite that IS a tip the fork listed is the fork's: not read again.
git -C "$BOX" checkout -qb on-tip "$(git --git-dir="$GH/bot-one/app.git" rev-parse pub)"
n3="$(commit n.txt on-tip)"
bundle "$n3" "^$(git --git-dir="$GH/bot-one/app.git" rev-parse pub)"
t recv-prereq-fork-tip-trusted "pushed $n3" "$(recv on-tip "$n3")"
git -C "$BOX" checkout -q fix-1 && git -C "$BOX" branch -qD pub on-pub clean-pub on-clean on-tip
# M1: a commit only in the fork NETWORK (another fork; one a force-push left
# dangling), named as a prerequisite or as a head with nothing sent, is read.
git init -q --bare "$GH/other/app.git"
git -C "$BOX" checkout -qb net "$c1"
ns="$(commit config.txt "AWS_KEY=AKIA$(printf 'ABCD%.0s' {1..4})")"
git -C "$BOX" push -q "$GH/other/app.git" net
git -C "$BOX" checkout -q fix-1 && git -C "$BOX" branch -qD net
echo "$GH/other/app.git/objects" >"$GH/bot-one/app.git/objects/info/alternates"
git -C "$BOX" fetch -q "$GH/other/app.git" net
git -C "$BOX" checkout -qb net-on "$ns"
nn="$(commit mine.txt mine)"
bundle "$nn" "^$ns"
t recv-network-prereq-read "refused secrets" "$(recv net-pre "$nn" | cut -d: -f1)"
rm -f "$TMP/in.bundle"
t recv-network-head-read "refused secrets" "$(recv net-head "$ns" | cut -d: -f1)"
t recv-network-not-on-fork "none none" "$(fork_sha net-pre) $(fork_sha net-head)"
rm -f "$GH/bot-one/app.git/objects/info/alternates"
git -C "$BOX" checkout -q fix-1 && git -C "$BOX" branch -qD net-on
# M2: what the host fetches from the fork is capped, the prerequisites' and
# the branch's alike.
git -C "$BOX" checkout -qb fat "$c1"
head -c 3000000 /dev/urandom >"$BOX/fat.bin"
fat="$(commit fat.txt fat)"
git -C "$BOX" push -q "$GH/bot-one/app.git" fat
git -C "$BOX" rm -q fat.bin
thin="$(commit fat.txt thin)"
bundle "$thin" "^$fat"
out="$(CREW_PUSH_MAX_FETCH=1048576 recv thin "$thin")"
t recv-need-fetch-capped "refused size" "$(cut -d: -f1 <<<"$out")"
t recv-need-fetch-capped-said yes "$(grep -q 'more than 1 MiB on the host' <<<"$out" && echo yes || echo "no: $out")"
t recv-branch-fetch-capped "refused size" "$(CREW_PUSH_MAX_FETCH=1048576 recv fat "$thin" | cut -d: -f1)"
t recv-fetch-within-cap "pushed $thin" "$(recv thin "$thin")"
git -C "$BOX" checkout -q fix-1 && git -C "$BOX" branch -qD fat
# ...and the cap is on both fetches TOGETHER (round 4): the branch (600 KB)
# and a prerequisite on another fork branch (600 KB), each within 1 MiB,
# are not; the prerequisite alone is.
git -C "$BOX" checkout -qb cum-a "$c1"
head -c 600000 /dev/urandom >"$BOX/cum-a.bin"
commit cum.txt a >/dev/null
git -C "$BOX" push -q "$GH/bot-one/app.git" cum-a
git -C "$BOX" checkout -qb cum-b "$c1"
head -c 600000 /dev/urandom >"$BOX/cum-b.bin"
cb="$(commit cum.txt b)"
git -C "$BOX" push -q "$GH/bot-one/app.git" cum-b
git -C "$BOX" rm -q cum-b.bin
cn="$(commit cum.txt small)"
bundle "$cn" "^$cb"
out="$(CREW_PUSH_MAX_FETCH=1048576 recv cum-a "$cn" - 1)"
t recv-fetches-capped-together "refused size" "$(cut -d: -f1 <<<"$out")"
t recv-fetches-capped-together-said yes "$(grep -q 'more than 1 MiB on the host' <<<"$out" && echo yes || echo "no: $out")"
t recv-one-fetch-within-cap "pushed $cn" "$(CREW_PUSH_MAX_FETCH=1048576 recv cum-new "$cn")"
git -C "$BOX" checkout -q fix-1 && git -C "$BOX" branch -qD cum-a cum-b
# At most 64 prerequisites are fetched by id; past that, `needs commits`
# (crew-push.sh's cue to send again against the copy alone).
mt="$(git -C "$BOX" rev-parse "$c1^{tree}")"
ps=()
for i in $(seq 1 65); do ps+=("$(git -C "$BOX" commit-tree "$mt" -p "$c1" -m "p$i")"); done
pargs=(); for x in "${ps[@]}"; do pargs+=(-p "$x"); done
pm="$(git -C "$BOX" commit-tree "$mt" "${pargs[@]}" -m all)"
git -C "$BOX" push -q "$GH/bot-one/app.git" "$pm:refs/heads/many"
ph="$(git -C "$BOX" commit-tree "$mt" "${pargs[@]}" -m mine)"
bundle "$ph" "${ps[@]/#/^}"
out="$(recv many-on "$ph")"
t recv-need-cap-refused "refused bundle" "$(cut -d: -f1 <<<"$out")"
t recv-need-cap-says-resend yes "$([[ "$out" == *"needs commits"*"past the 64"* ]] && echo yes || echo "no: $out")"
t recv-need-cap-not-on-fork none "$(fork_sha many-on)"
# M-B: the gate's byte budget. One commit naming one 1 MiB blob 200 times
# would have the gate read 200 MiB: refused as unscanned, at once. Within
# the budget it pushes, under the default caps: the gate writes out about
# 200 MiB of those random lines, under its scratch's 256 MiB a file (r5, L3).
git -C "$BOX" checkout -qb fan
fb="$(head -c 1048576 /dev/urandom | git -C "$BOX" hash-object -w --stdin)"
ft="$({ git -C "$BOX" ls-tree HEAD; for i in $(seq 1 200); do printf '100644 blob %s\tf%05d.txt\n' "$fb" "$i"; done; } | git -C "$BOX" mktree)"
fc="$(git -C "$BOX" commit-tree "$ft" -p HEAD -m fan)"
bundle "$fc"
SECONDS=0
out="$(CREW_PUSH_GATE_BYTES=104857600 recv fan "$fc")"
t recv-gate-budget-unscanned "refused unscanned" "$(cut -d: -f1 <<<"$out")"
t recv-gate-budget-said yes "$(grep -q 'would read more than 100 MiB' <<<"$out" && echo yes || echo "no: $out")"
t recv-gate-budget-quick yes "$([ "$SECONDS" -lt 60 ] && echo yes || echo "no: ${SECONDS}s")"
t recv-gate-budget-within "pushed $fc" "$(recv fan "$fc")"
git -C "$BOX" checkout -q fix-1 && git -C "$BOX" branch -qD fan
# H1 (round 4): the gate never writes a line's file name once a line, and its
# scratch is capped. A file of 1 MiB of newlines at a path near 1000 bytes
# long (once ~1 GiB written out) passes a gate whose files may hold 64 KiB;
# 300 KB of lines the gate must read, under that cap, is `refused size`, in
# a file and in a commit's message alike; under a 1 MiB cap it pushes (the
# path is written once, not once a line).
comp="$(printf 'd%.0s' {1..120})"
deep() { # BLOB — a commit on fix-1 adding BLOB at a path 8 x 121 bytes deep
  local tr i
  tr="$(printf '100644 blob %s\tf\n' "$1" | git -C "$BOX" mktree)"
  for i in 8 7 6 5 4 3 2 1; do tr="$(printf '040000 tree %s\t%s\n' "$tr" "$comp$i" | git -C "$BOX" mktree)"; done
  tr="$({ git -C "$BOX" ls-tree HEAD; printf '040000 tree %s\tdeep\n' "$tr"; } | git -C "$BOX" mktree)"
  git -C "$BOX" commit-tree "$tr" -p HEAD -m "${2:-deep}"
}
nl="$(deep "$(head -c 1048576 /dev/zero | tr '\0' '\n' | git -C "$BOX" hash-object -w --stdin)")"
bundle "$nl"
t recv-gate-empty-lines-bundle-small yes "$([ "$(stat -c %s "$TMP/in.bundle")" -lt 65536 ] && echo yes || echo no)"
t recv-gate-empty-lines-never-written "pushed $nl" "$(CREW_PUSH_GATE_DISK=65536 recv gate-nl "$nl")"
yes 'abcdefghijklmnopqrst' | head -c 300000 >"$TMP/lines"
ln="$(deep "$(git -C "$BOX" hash-object -w "$TMP/lines")")"
bundle "$ln"
out="$(CREW_PUSH_GATE_DISK=65536 recv gate-ln "$ln")"
t recv-gate-scratch-capped "refused size" "$(cut -d: -f1 <<<"$out")"
t recv-gate-scratch-capped-said yes "$(grep -q 'secrets gate would write more than 64 KiB a file' <<<"$out" && echo yes || echo "no: $out")"
t recv-gate-scratch-capped-not-on-fork none "$(fork_sha gate-ln)"
t recv-gate-scratch-within "pushed $ln" "$(CREW_PUSH_GATE_DISK=1048576 recv gate-ln2 "$ln")"
lm="$(git -C "$BOX" commit-tree "$(git -C "$BOX" rev-parse "HEAD^{tree}")" -p HEAD -F "$TMP/lines")"
bundle "$lm"
t recv-gate-message-capped "refused size" "$(CREW_PUSH_GATE_DISK=65536 recv gate-lm "$lm" | cut -d: -f1)"
# The cap is exact (r5, L5; PUSH_DISK holds two such files, no slack): 96
# KiB of lines under a 64 KiB cap is refused, 48 KiB of them is not.
yes 'abcdefghijklmnopqrst' | head -c 98304 >"$TMP/lines96"
l96="$(deep "$(git -C "$BOX" hash-object -w "$TMP/lines96")")"
bundle "$l96"
t recv-gate-cap-exact-over "refused size" "$(CREW_PUSH_GATE_DISK=65536 recv gate-l96 "$l96" | cut -d: -f1)"
yes 'abcdefghijklmnopqrst' | head -c 49152 >"$TMP/lines48"
l48="$(deep "$(git -C "$BOX" hash-object -w "$TMP/lines48")")"
bundle "$l48"
t recv-gate-cap-exact-under "pushed $l48" "$(CREW_PUSH_GATE_DISK=65536 recv gate-l48 "$l48")"
# Run by hand, push-recv.sh's own default cap is the floor's (r5, L3).
# shellcheck disable=SC2016 # the sed program matches the script's text
t recv-gate-disk-default-is-the-floors "$(cd "$ROOT/fleet-floor/server" && python3 -c 'from floor import hostpush; print(hostpush.GATE_DISK)')" \
  "$(sed -n 's/^GATE_DISK="$(cap CREW_PUSH_GATE_DISK \([0-9]*\))"$/\1/p' "$RECV")"
# A host whose awk swallows its EFBIG (busybox awk; here a stand-in that
# drops awk's error and exits 0): the scratch cut short at the cap, with a
# token after the cut, is still `refused size`, never pushed (r5, L1).
mkdir -p "$TMP/swallow"
HP_REAL_AWK="$(command -v awk)"; export HP_REAL_AWK
# Its own errors pass, with its status; a write past the cap is dropped
# silently, status 0, as busybox awk does, and the rest of its input is
# still read: gawk stops reading at its EFBIG (mawk does not), and the
# writer upstream, cut off, would fail the scan before its end line is
# ever looked at.
cat >"$TMP/swallow/awk" <<'SWALLOW'
#!/bin/bash
e="$(mktemp)"; "$HP_REAL_AWK" "$@" 2>"$e"; rc=$?
if grep -qi 'file too large' "$e"; then rm -f "$e"; [ -t 0 ] || cat >/dev/null; exit 0; fi
cat "$e" >&2; rm -f "$e"; exit "$rc"
SWALLOW
chmod +x "$TMP/swallow/awk"
git -C "$BOX" checkout -qb swallow fix-1
cp "$TMP/lines" "$BOX/aa-fill.txt"
sw="$(commit zz-key.txt "k=gh""p_$(head -c 400 /dev/urandom | tr -dc 'A-Za-z0-9' | head -c 36)")"
bundle "$sw"
out="$(PATH="$TMP/swallow:$PATH" CREW_PUSH_GATE_DISK=65536 recv gate-sw "$sw")"
t recv-gate-awk-swallows-efbig "refused size" "$(cut -d: -f1 <<<"$out")"
t recv-gate-awk-swallows-not-on-fork none "$(fork_sha gate-sw)"
git -C "$BOX" checkout -q fix-1 && git -C "$BOX" branch -qD swallow
# A key at the start of a line, or of a file, is read on the host's gate
# too (r5, M1): a file that is only the key, a key starting a line, one at
# the end of a file with no newline, one after a CRLF line; and keys glued
# to a word character (#1070): after an escaped newline in a JSON string,
# after a URL-encoded quote, after an ANSI colour code (r1, M2).
hp_rand() { head -c 400 /dev/urandom | tr -dc 'A-Za-z0-9' | head -c "$1"; }
HP_SK="sk-""proj-$(hp_rand 40)"
HP_ANT="sk-""ant-api03-$(hp_rand 48)"
hp_b64u() { head -c 2000 /dev/urandom | tr -dc 'A-Za-z0-9_-' | head -c "$1"; }
HP_SK_LONG="sk-""proj-$(hp_b64u 156)"
HP_ANT_LONG="sk-""ant-api03-$(hp_b64u 93)AA"
HP_OR="sk-""or-v1-$(head -c 400 /dev/urandom | od -An -tx1 | tr -dc 0-9a-f | head -c 64)"
# Keys only the escaped rule reads (r2, C9): 32 hex after an escaped
# newline, 22 url-safe characters after grep's colour and erase-line.
HP_HEX32="sk-""$(head -c 400 /dev/urandom | od -An -tx1 | tr -dc 0-9a-f | head -c 32)"
HP_L22="sk-""Q$(hp_b64u 21)"
hp_sk=0
for c in only start noeol crlf json pct ansi esc csi; do
  git -C "$BOX" checkout -qB "sk-$c" fix-1
  case "$c" in
    only) printf '%s\n' "$HP_SK" >"$BOX/key.txt" ;;
    start) printf 'notes for the build\n%s is the key\n' "$HP_SK" >"$BOX/key.txt" ;;
    noeol) printf 'notes\n%s' "$HP_ANT" >"$BOX/key.txt" ;;
    crlf) printf 'notes\r\n%s\r\nmore\r\n' "$HP_ANT" >"$BOX/key.txt" ;;
    json) printf '{"env": "A=1\\n%s"}\n' "$HP_SK_LONG" >"$BOX/key.txt" ;;
    pct) printf 'curl "https://x.invalid/?q=%%22%s%%22"\n' "$HP_ANT_LONG" >"$BOX/key.txt" ;;
    ansi) printf '\033[32m%s\033[0m\n' "$HP_OR" >"$BOX/key.txt" ;;
    esc) printf '{"env": "A=1\\n%s"}\n' "$HP_HEX32" >"$BOX/key.txt" ;;
    csi) printf '\033[01;31m\033[K%s\033[m\033[K\n' "$HP_L22" >"$BOX/key.txt" ;;
  esac
  git -C "$BOX" add key.txt; git -C "$BOX" commit -qm "$c"
  ks="$(git -C "$BOX" rev-parse HEAD)"
  bundle "$ks"
  out="$(recv "sk-$c" "$ks")"
  [ "$(cut -d: -f1 <<<"$out") $(fork_sha "sk-$c")" = "refused secrets none" ] && [[ "$out" == *"key.txt"* ]] && hp_sk=$((hp_sk + 1))
done
t recv-key-at-line-start-refused 9 "$hp_sk"
git -C "$BOX" checkout -q fix-1 && git -C "$BOX" branch -qD sk-only sk-start sk-noeol sk-crlf sk-json sk-pct sk-ansi sk-esc sk-csi
# The host's gate fails closed when a reader of its scan dies (r2, C1):
# its token grep out of memory before the key in a later file, and its
# file-name grep (a clean push). Refused unscanned, the fork untouched, and the reason in
# the host's log of the run (the gate's stderr); never pushed.
mkdir -p "$TMP/failbin"
cat >"$TMP/failbin/grep" <<SHIM
#!/usr/bin/env bash
for a; do
  if [ "\$a" = "\${HP_FAIL_ARG:-}" ]; then echo "grep: memory exhausted" >&2; exit 2; fi
done
exec $(command -v grep) "\$@"
SHIM
chmod +x "$TMP/failbin/grep"
hp_c1=0
for a in -noaE -zaiE; do
  git -C "$BOX" checkout -qB "c1$a" fix-1
  printf 'clean\n' >"$BOX/a.txt"; printf 'notes, no key\n' >"$BOX/z.txt"
  [ "$a" = -zaiE ] || printf 'OPENAI_API_KEY=%s\n' "$HP_SK_LONG" >"$BOX/z.txt"
  git -C "$BOX" add a.txt z.txt; git -C "$BOX" commit -qm "c1 $a"
  ks="$(git -C "$BOX" rev-parse HEAD)"
  bundle "$ks"
  out="$(PATH="$TMP/failbin:$PATH" HP_FAIL_ARG="$a" recv "c1$a" "$ks")"
  [ "$(cut -d: -f1 <<<"$out") $(fork_sha "c1$a")" = "refused unscanned none" ] && [[ "$out" == *"secrets gate could not"* ]] \
    && grep -q '^secrets gate: .* failed' "$TMP/host.err" && hp_c1=$((hp_c1 + 1))
done
t recv-scan-reader-dies-refused 2 "$hp_c1"
git -C "$BOX" checkout -q fix-1 && git -C "$BOX" branch -qD c1-noaE c1-zaiE
# The gate's last stage fails closed on the host too (r3, C1): with every
# `sort -u` in the gate failing (only there: its TMPDIR is gate.tmp), the
# key's hit is lost with it, and the push is still refused unscanned,
# never pushed.
mkdir -p "$TMP/sortbin"
cat >"$TMP/sortbin/sort" <<SHIM
#!/usr/bin/env bash
case "\${TMPDIR:-}" in */gate.tmp)
  for a; do [ "\$a" != -u ] || { echo "sort: memory exhausted" >&2; exit 2; }; done ;;
esac
exec $(command -v sort) "\$@"
SHIM
chmod +x "$TMP/sortbin/sort"
git -C "$BOX" checkout -qB c1-sort fix-1
printf 'OPENAI_API_KEY=%s\n' "$HP_SK_LONG" >"$BOX/z.txt"
git -C "$BOX" add z.txt; git -C "$BOX" commit -qm "c1 sort"
ks="$(git -C "$BOX" rev-parse HEAD)"
bundle "$ks"
out="$(PATH="$TMP/sortbin:$PATH" recv c1-sort "$ks")"
t recv-gate-last-sort-refused "refused unscanned none" "$(cut -d: -f1 <<<"$out") $(fork_sha c1-sort)"
# The gate's own time (r3, C3): what is left of the run's deadline less
# the steps after it. A gate past it (a grep in it that hangs) is killed,
# its whole group, and the push is refused unscanned as too large or slow
# to scan, well before the floor's deadline; never pushed. A deadline with
# no time left for a gate (33 s, less the 30 s tail) refuses before it starts.
mkdir -p "$TMP/slowbin"
cat >"$TMP/slowbin/grep" <<SHIM
#!/usr/bin/env bash
case "\${TMPDIR:-}" in */gate.tmp) sleep 300 ;; esac
exec $(command -v grep) "\$@"
SHIM
chmod +x "$TMP/slowbin/grep"
hp_t0=$SECONDS
out="$(PATH="$TMP/slowbin:$PATH" CREW_PUSH_DEADLINE_S=40 CREW_PUSH_GATE_TAIL_S=1 recv c1-sort "$ks")"
hp_took=$((SECONDS - hp_t0))
t recv-gate-past-its-time-refused "refused unscanned none 1" \
  "$(cut -d: -f1 <<<"$out") $(fork_sha c1-sort) $([[ "$out" == *"too large or slow to scan"* || "$out" == *"no time was left"* ]] && echo 1)"
t recv-gate-killed-in-its-time 1 "$((hp_took < 90))"
t recv-gate-no-time-left "refused unscanned: no time was left" "$(CREW_PUSH_DEADLINE_S=33 recv c1-sort "$ks" | cut -d' ' -f1-6)"
# Under the reserve's cap (CREW_PUSH_CAPPED, #1070 r4 N1) a gate out of
# time is the cap's: `refused time`, which the floor queues again for a
# regular worker; never `unscanned`, never "split it".
out="$(PATH="$TMP/slowbin:$PATH" CREW_PUSH_CAPPED=1 CREW_PUSH_DEADLINE_S=12 CREW_PUSH_GATE_TAIL_S=1 recv c1-sort "$ks")"
t recv-capped-gate-past-its-time-is-time "refused time none 0" \
  "$(cut -d: -f1 <<<"$out") $(fork_sha c1-sort) $(grep -c 'Split' <<<"$out")"
t recv-capped-no-time-left-is-time "refused time" "$(CREW_PUSH_CAPPED=1 CREW_PUSH_DEADLINE_S=33 recv c1-sort "$ks" | cut -d: -f1)"
git -C "$BOX" checkout -q fix-1 && git -C "$BOX" branch -qD c1-sort
# The floor's reserved worker over the real push-recv.sh (round 4's
# forensics, N1): its gate is given the run's own deadline, never the cap's,
# so a reserve with 34 s left still pushes an ordinary change; and a gate out
# of time under the cap is requeued for a regular worker, never penalised.
git -C "$BOX" checkout -qb reserve-late fix-1
rl="$(commit r.txt "an ordinary change")"
bundle "$rl"
mkdir -p "$TMP/rconf/credentials/entries/gh--bot-one"
printf 'b1 claude builder creds=gh:bot-one\n' >"$TMP/rconf/fleet.roster"
printf 'HOST_MIRROR=1\nFLEET_REPO=acme/app\n' >"$TMP/rconf/fleet.conf"
printf 'ghp_MEMBER' >"$TMP/rconf/credentials/entries/gh--bot-one/secret"
printf 'svc=gh\nlogin=bot-one\n' >"$TMP/rconf/credentials/entries/gh--bot-one/meta"
reserve() { # SCENARIO [PATH-FIRST] — the reserved worker's verdict on $TMP/in.bundle
  CREW_CONFIG_DIR="$TMP/rconf" CREW_FLOOR_STORE="$TMP/rfleet.sqlite" CREW_PUSH_MEM_SCOPE=0 CREW_PUSH_GITHUB="$GH" \
    CREW_PUSH_PATH="${2:+$2:}$TMP/ghbin:/usr/local/bin:/usr/bin:/bin" CREW_PUSH_READY_RECHECK_S=0 \
    PYTHONPATH="$ROOT/fleet-floor/server" python3 - "$1" "$TMP/in.bundle" "$STATE" "$rl" 2>/dev/null <<'PY'
import json, sys
from floor import hostpush
sc, bundle, state, head = sys.argv[1:5]
FORK = {"fork": True, "full_name": "bot-one/app", "default_branch": "main", "owner": {"login": "bot-one"},
        "parent": {"full_name": "acme/app"}}
def gh(args, token, *a, **k):
    if " ".join(args).startswith("api --method=GET -- repos/bot-one/app"):
        return 0, json.dumps(FORK).encode(), b""
    return 1, b"", b"HTTP 404: Not Found\n"
class Pool:
    def __init__(self): self.penalized, self.requeued = [], []
    def on_reserve(self, box): return True
    def penalize(self, box, s): self.penalized.append(s)
    def requeue(self, box, mid, msg): self.requeued.append(mid)
if sc == "late":       # the reserve's 150 s after a 116 s hand-over
    hostpush.RESERVE_RUN_S = 34
else:                  # a gate out of its own time (about 9 s) inside the cap
    hostpush.RUN_BASE_S, hostpush.RESERVE_RUN_S = 40, 30
msg = {"type": "push", "body": json.dumps({"branch": "reserve-late", "head": head, "force": False,
                                           "nonce": "0123456789abcdef0123456789abcdef"})}
p = Pool()
res = hostpush.run_pooled("b1", "m1", msg, pushes=p, answer_fn=lambda *a, **k: hostpush.answer(
    *a, gh=gh, command=lambda b, n: ["cat", bundle], mirror_base=state, fleet="f1", **k))
body = json.loads(res[2].decode()) if res else {}
print("verdict", body.get("outcome", "none"), body.get("gate", "-"), p.requeued, p.penalized, "Split" in body.get("reason", ""))
PY
} # the floor logs to stdout: only its verdict line
verdict() { sed -n 's/^verdict //p'; }
t reserve-34s-left-pushes "pushed - [] [] False $rl" "$(reserve late | verdict) $(fork_sha reserve-late)"
git --git-dir="$GH/bot-one/app.git" update-ref -d refs/heads/reserve-late
t reserve-gate-out-of-time-requeued "none - ['m1'] [] False none" "$(reserve slowgate "$TMP/slowbin" | verdict) $(fork_sha reserve-late)"
git -C "$BOX" checkout -q fix-1 && git -C "$BOX" branch -qD reserve-late
# The budget counts what the gate reads: both sides of a change (a big file
# taken out), and nothing the fork already holds (round 3).
git -C "$BOX" checkout -qb bigbase "$c1"
head -c 2000000 /dev/urandom >"$BOX/base.bin"
commit base.txt big >/dev/null
git -C "$BOX" push -q "$GH/bot-one/app.git" bigbase
git -C "$BOX" fetch -q fork bigbase:refs/remotes/fork/bigbase
b1="$(commit base.txt small)"
bundle "$b1"
# Stacked on another branch of the fork (a new branch on bigbase's tip, which
# the copy lacks): that branch's history is the fork's, never counted.
t recv-budget-stacked-on-fork-branch "pushed $b1" "$(CREW_PUSH_GATE_BYTES=1048576 recv stacked "$b1")"
t recv-budget-fork-history-not-counted "pushed $b1" "$(CREW_PUSH_GATE_BYTES=1048576 recv bigbase "$b1")"
git -C "$BOX" fetch -q fork bigbase:refs/remotes/fork/bigbase
git -C "$BOX" rm -q base.bin
b2="$(commit base.txt gone)"
bundle "$b2"
t recv-budget-old-side-counted "refused unscanned" "$(CREW_PUSH_GATE_BYTES=1048576 recv bigbase "$b2" | cut -d: -f1)"
# Fail-closed: an object it cannot size, a step of it that fails.
REALGIT="$(command -v git)"
mkdir -p "$TMP/gitwrap"
cat >"$TMP/gitwrap/git" <<WRAP
#!/usr/bin/env bash
for a in "\$@"; do
  if [ "\$a" = '--batch-check=%(objectsize)' ]; then
    cat >/dev/null
    case "\$(cat "$TMP/gitwrap/mode")" in
      unsized) echo "x missing" ;;
      fail) echo 5; exit 1 ;;
    esac
    exit 0
  fi
done
exec "$REALGIT" "\$@"
WRAP
chmod +x "$TMP/gitwrap/git"
bundle "$b2"
echo unsized >"$TMP/gitwrap/mode"
t recv-budget-unsized-refused "refused unscanned" "$(PATH="$TMP/gitwrap:$PATH" recv bigbase "$b2" | cut -d: -f1)"
echo fail >"$TMP/gitwrap/mode"
t recv-budget-step-failed-refused "refused unscanned" "$(PATH="$TMP/gitwrap:$PATH" recv bigbase "$b2" | cut -d: -f1)"
t recv-budget-within "pushed $b2" "$(recv bigbase "$b2")"
# A commit's message and its trees are read too: counted.
head -c 2000000 /dev/zero | tr '\0' 'm' >"$TMP/msg"
bm="$(git -C "$BOX" commit-tree "$(git -C "$BOX" rev-parse "$b2^{tree}")" -p "$b2" -F "$TMP/msg")"
bundle "$bm"
t recv-budget-message-counted "refused unscanned" "$(CREW_PUSH_GATE_BYTES=1048576 recv bigbase "$bm" | cut -d: -f1)"
eb="$(git -C "$BOX" hash-object -w --stdin </dev/null)"
bt="$(for i in $(seq 1 40000); do printf '100644 blob %s\tsub/e%06d\n' "$eb" "$i"; done | sed 's#sub/##' | git -C "$BOX" mktree)"
bt="$(printf '040000 tree %s\tsub\n' "$bt" | git -C "$BOX" mktree)"
btc="$(git -C "$BOX" commit-tree "$bt" -p "$b2" -m trees)"
bundle "$btc"
t recv-budget-trees-counted "refused unscanned" "$(CREW_PUSH_GATE_BYTES=1048576 recv bigbase "$btc" | cut -d: -f1)"
git -C "$BOX" checkout -q fix-1 && git -C "$BOX" branch -qD bigbase
# ...nor anything the host's copy holds: a fork far behind its upstream,
# and a push on top of the upstream's big history.
G2="$TMP/github2"
git init -q --bare -b main "$G2/acme/app.git"
git -C "$TMP/seed" push -q "$G2/acme/app.git" main
git clone -q --bare "$G2/acme/app.git" "$G2/bot-one/app.git"
git clone -q "$G2/acme/app.git" "$TMP/up2"
head -c 2000000 /dev/urandom >"$TMP/up2/up.bin"
git -C "$TMP/up2" add up.bin && git -C "$TMP/up2" commit -qm up && git -C "$TMP/up2" push -q origin main
M2="$TMP/state2/mirrors/f1/acme/app.git"
git clone -q --mirror "$G2/acme/app.git" "$M2"
printf 'tiny\n' >"$TMP/up2/t.txt"
git -C "$TMP/up2" add t.txt && git -C "$TMP/up2" commit -qm tiny
u2="$(git -C "$TMP/up2" rev-parse HEAD)"
git -C "$TMP/up2" update-ref "refs/crew-push/$NONCE" "$u2"
git -C "$TMP/up2" bundle create -q "$TMP/up2.bundle" "refs/crew-push/$NONCE" ^origin/main 2>/dev/null
w="$(mktemp -d "$TMP/work.XXXXXX")"; cp "$TMP/up2.bundle" "$w/in.bundle"
out="$(PATH="$TMP/ghbin:$PATH" CREW_PUSH_GITHUB="$G2" CREW_PUSH_TOKEN=tok GH_TOKEN=tok READY_PUSH_RECHECK_SECONDS=0 \
  CREW_PUSH_GATE_BYTES=1048576 bash "$RECV" "$M2" "$w" "$w/in.bundle" b1 m-up acme/app bot-one/app main up-tiny "$u2" - 0 \
  "$(stat -c %s "$w/in.bundle")" 2>/dev/null | tail -1)"
rm -rf "$w"
t recv-budget-copy-history-not-counted "pushed $u2" "$out"
# The bundle's fetch is capped too (round 4, L2): a few bytes of delta
# against the copy's 2 MB blob is a thin pack, and index-pack appends the
# base, whole. Past CREW_PUSH_MAX_BYTES, `refused size`.
printf 'one more line\n' >>"$TMP/up2/up.bin"
git -C "$TMP/up2" commit -qam thin
u3="$(git -C "$TMP/up2" rev-parse HEAD)"
git -C "$TMP/up2" update-ref "refs/crew-push/$NONCE" "$u3"
git -C "$TMP/up2" bundle create -q "$TMP/up3.bundle" "refs/crew-push/$NONCE" ^origin/main 2>/dev/null
recv2() { # BRANCH HEAD [BUNDLE CAP] — push-recv.sh against the second "GitHub" and copy
  local w; w="$(mktemp -d "$TMP/work.XXXXXX")"; cp "$TMP/up3.bundle" "$w/in.bundle"
  PATH="$TMP/ghbin:$PATH" CREW_PUSH_GITHUB="$G2" CREW_PUSH_TOKEN=tok GH_TOKEN=tok READY_PUSH_RECHECK_SECONDS=0 \
    CREW_PUSH_MAX_BYTES="${3:-536870912}" bash "$RECV" "$M2" "$w" "$w/in.bundle" b1 m-thin acme/app bot-one/app main \
    "$1" "$2" - 0 "$(stat -c %s "$w/in.bundle")" 2>/dev/null | tail -1
  rm -rf "$w"
}
t recv-thin-bundle-is-small yes "$([ "$(stat -c %s "$TMP/up3.bundle")" -lt 65536 ] && echo yes || echo no)"
out="$(recv2 thin-capped "$u3" 1048576)"
t recv-bundle-fetch-capped "refused size" "$(cut -d: -f1 <<<"$out")"
t recv-bundle-fetch-capped-said yes "$(grep -q 'delta bases appended, would write more than 1 MiB' <<<"$out" && echo yes || echo "no: $out")"
t recv-bundle-fetch-within-cap "pushed $u3" "$(recv2 thin-ok "$u3")"
# The scanner's every exit but 0 refuses: 2 (malformed), anything else
# (killed, timed out) as size.
bundle "$c8"
printf 'print("the bundle is malformed: stand-in"); raise SystemExit(2)\n' >"$TMP/scan2"
printf 'raise SystemExit(7)\n' >"$TMP/scan7"
printf 'import os\nos.kill(os.getpid(), 9)\n' >"$TMP/scan9"
out="$(CREW_PUSH_SCAN="$TMP/scan2" recv fix-1 "$c8")"
t recv-scan-rc2-refused "refused bundle: the bundle is malformed: stand-in" "$out"
out="$(CREW_PUSH_SCAN="$TMP/scan7" recv fix-1 "$c8")"
t recv-scan-rc-other-refused "refused size" "$(cut -d: -f1 <<<"$out")"
out="$(CREW_PUSH_SCAN="$TMP/scan9" recv fix-1 "$c8")"
t recv-scan-killed-refused "refused size" "$(cut -d: -f1 <<<"$out")"
# M-A: a deadline that stops the run once its push to GitHub began: the
# floor says unknown, every step goes with it, and the fork is never
# written after the verdict.
printf '#!/bin/sh\nsleep 8\n' >"$GH/bot-one/app.git/hooks/pre-receive"
chmod +x "$GH/bot-one/app.git/hooks/pre-receive"
git -C "$BOX" checkout -qb slow
s1="$(commit s.txt slow)"
bundle "$s1"
out="$(PYTHONPATH="$ROOT/fleet-floor/server" python3 - "$RECV" "$M" "$TMP" "$GH" "$s1" <<'PY'
import os, shutil, sys, tempfile, time
from floor import hostpush
recv, mirror, tmp, gh, head = sys.argv[1:6]
work = tempfile.mkdtemp(dir=tmp, prefix="slow.")
shutil.copy(tmp + "/in.bundle", work + "/in.bundle")
env = hostpush.recv_env("tok", work, tmp)
env.update({"PATH": tmp + "/ghbin:/usr/local/bin:/usr/bin:/bin", "CREW_PUSH_GITHUB": gh, "READY_PUSH_RECHECK_SECONDS": "0"})
argv = ["bash", recv, mirror, work, work + "/in.bundle", "b1", "m-slow", "acme/app", "bot-one/app", "main", "slow",
        head, "-", "0", str(os.path.getsize(work + "/in.bundle"))]
got = hostpush.run_recv(argv, env, 5)
print(got[0], got[1])
def holding(path):
    n = 0
    for d in os.listdir("/proc"):
        try:
            if d.isdigit() and path.encode() in open("/proc/%s/cmdline" % d, "rb").read():
                n += 1
        except OSError:
            pass
    return n
time.sleep(0.3)
print("left", holding(work), holding(gh + "/bot-one"))
shutil.rmtree(work, ignore_errors=True)
PY
)"
t recv-slow-push-unknown "refused unknown" "$(head -1 <<<"$out")"
t recv-slow-push-nothing-left "left 0 0" "$(sed -n 2p <<<"$out")"
sleep 6
t recv-slow-push-fork-untouched none "$(fork_sha slow)"
rm -f "$GH/bot-one/app.git/hooks/pre-receive"
git -C "$BOX" checkout -q fix-1 && git -C "$BOX" branch -qD slow
# The push step: GitHub refusing the branch is `push` (nothing landed); the
# step's own deadline is `unknown`, never "nothing was pushed" (round 3).
git -C "$BOX" checkout -qb hooked
h1="$(commit h.txt hooked)"
bundle "$h1"
printf '#!/bin/sh\nexit 1\n' >"$GH/bot-one/app.git/hooks/pre-receive"
chmod +x "$GH/bot-one/app.git/hooks/pre-receive"
out="$(recv hooked "$h1")"
t recv-push-rejected "refused push" "$(cut -d: -f1 <<<"$out")"
t recv-push-rejected-names-it yes "$(grep -q 'pre-receive hook declined' <<<"$out" && echo yes || echo "no: $out")"
printf '#!/bin/sh\nsleep 14\nexit 1\n' >"$GH/bot-one/app.git/hooks/pre-receive"
out="$(CREW_PUSH_STEP_S=6 recv hooked "$h1")"
t recv-push-step-deadline-unknown "refused unknown" "$(cut -d: -f1 <<<"$out")"
t recv-push-step-deadline-says-check yes "$(grep -q 'Check the fork' <<<"$out" && echo yes || echo "no: $out")"
sleep 10
rm -f "$GH/bot-one/app.git/hooks/pre-receive"
git -C "$BOX" checkout -q fix-1 && git -C "$BOX" branch -qD hooked

# The host's copy is never written.
t recv-copy-untouched "$before" "$(mirror_state)"
t recv-quarantine-never-in-copy 0 "$(git -C "$M" for-each-ref refs/crew-push | grep -c .)"
t recv-scratch-gone 0 "$(find "$TMP" -maxdepth 1 -name 'work.*' | grep -c .)"

# --- the shim's writes -----------------------------------------------------------
SHIM="$SHARED/bin/crew-gh.sh"
mkdir -p "$TMP/cwd" && git init -q -b feat/9 "$TMP/cwd"
git -C "$TMP/cwd" config crew.fork-upstream acme/app
git -C "$TMP/cwd" config crew.fork-repository bot-one/app
parse() { (cd "$TMP/cwd" && DUTY_DIR="$TMP/nowhere" bash "$SHIM" --parse "$@") 2>&1 || echo pass; }
t parse-pr-create 'write pr-create {"repo":"acme/app","branch":"feat/9","title":"T","body":"B"}' \
  "$(parse pr create --draft --title T --body B)"
t parse-pr-create-base-head 'write pr-create {"repo":"acme/app","branch":"x","title":"T","body":"","base":"dev"}' \
  "$(parse pr create -t T -B dev -H bot-one:x)"
printf 'from file\n' >"$TMP/body.md"
t parse-pr-create-body-file 'write pr-create {"repo":"acme/app","branch":"feat/9","title":"T","body":"from file\n"}' \
  "$(parse pr create -t T -F "$TMP/body.md")"
t parse-pr-ready 'write pr-ready {"repo":"acme/app","pr":12}' "$(parse pr ready 12)"
t parse-pr-ready-undo 'write pr-draft {"repo":"acme/app","pr":12}' "$(parse pr ready 12 -R acme/app --undo)"
t parse-pr-comment 'write comment {"repo":"acme/app","number":3,"body":"hi"}' "$(parse pr comment 3 --body hi)"
t parse-issue-comment 'write comment {"repo":"acme/app","number":3,"body":"x"}' "$(parse issue comment 3 -b x)"
t parse-pr-edit 'write pr-edit {"repo":"acme/app","pr":4,"title":"New"}
write label-add {"repo":"acme/app","number":4,"labels":["rerun-owed"]}
write review-request {"repo":"acme/app","pr":4,"reviewers":["a","b"]}' \
  "$(parse pr edit 4 --title New --add-label rerun-owed --add-reviewer a,b)"
t parse-issue-edit-label 'write label-add {"repo":"acme/app","number":7,"labels":["state:needs-human"]}' \
  "$(parse issue edit 7 -R acme/app --add-label state:needs-human)"
t parse-claim 'write issue-claim {"repo":"acme/app","number":5,"action":"claim","assignee":"bot-one"}' \
  "$(parse issue edit 5 -R acme/app --add-assignee bot-one --remove-label ready --add-label claimed)"
t parse-withdraw 'write issue-claim {"repo":"acme/app","number":5,"action":"withdraw","assignee":"bot-one"}' \
  "$(parse issue edit 5 -R acme/app --remove-assignee bot-one)"
# Another name goes to the host as named, which assigns only the member itself.
t parse-withdraw-another 'write issue-claim {"repo":"acme/app","number":5,"action":"withdraw","assignee":"bob"}' \
  "$(parse issue edit 5 -R acme/app --remove-assignee bob)"
t parse-restore-ready-alone 'write issue-claim {"repo":"acme/app","number":5,"action":"restore"}' \
  "$(parse issue edit 5 -R acme/app --add-label ready)"
# Bodies keep their trailing newlines.
printf 'para\n\n' >"$TMP/body2.md"
t parse-body-trailing-newlines 'write pr-create {"repo":"acme/app","branch":"feat/9","title":"T","body":"para\n\n"}' \
  "$(parse pr create -t T -F "$TMP/body2.md")"
t parse-body-stdin-trailing-newlines 'write comment {"repo":"acme/app","number":3,"body":"x\n\n"}' \
  "$(cd "$TMP/cwd" && printf 'x\n\n' | DUTY_DIR="$TMP/nowhere" bash "$SHIM" --parse pr comment 3 -F -)"
t parse-api-input-trailing-newlines 'write pr-edit {"repo":"acme/app","pr":3,"body":"log\n"}' \
  "$(cd "$TMP/cwd" && printf '{"body":"log\\n"}' | DUTY_DIR="$TMP/nowhere" bash "$SHIM" --parse api -X PATCH repos/acme/app/pulls/3 --input -)"
t parse-restore 'write issue-claim {"repo":"acme/app","number":5,"action":"restore"}' \
  "$(parse issue edit 5 -R acme/app --remove-label claimed --add-label ready)"
t parse-api-comment 'write comment {"repo":"acme/app","number":3,"body":"b=c"}' \
  "$(parse api repos/acme/app/issues/3/comments -X POST -f 'body=b=c')"
t parse-api-review-request 'write review-request {"repo":"acme/app","pr":3,"reviewers":["human"]}' \
  "$(parse api repos/acme/app/pulls/3/requested_reviewers -f 'reviewers[]=human')"
t parse-api-pr-body 'write pr-edit {"repo":"acme/app","pr":3,"body":"round log"}' \
  "$(cd "$TMP/cwd" && printf '{"body":"round log"}' | DUTY_DIR="$TMP/nowhere" bash "$SHIM" --parse api -X PATCH repos/acme/app/pulls/3 --input -)"
# Everything else still runs the box's own gh (refused from #1024's PR 3).
t parse-claim-odd-shape pass "$(parse issue edit 5 --add-assignee x --add-label ready)"
t parse-issue-edit-title pass "$(parse issue edit 5 --title x)"
t parse-pr-close pass "$(parse pr close 5)"
t parse-pr-merge pass "$(parse pr merge 5)"
t parse-pr-create-fill pass "$(parse pr create --fill)"
t parse-pr-create-no-title pass "$(parse pr create --body x)"
t parse-api-file-body pass "$(parse api repos/acme/app/issues/3/comments -F body=@/etc/passwd)"
t parse-api-other-field pass "$(parse api repos/acme/app/issues/3/comments -f body=x -f extra=y)"
t parse-api-delete-ref pass "$(parse api -X DELETE repos/acme/app/git/refs/heads/x)"
t parse-api-input-file pass "$(parse api -X PATCH repos/acme/app/pulls/3 --input body.json)"
t parse-api-input-other-key pass "$(cd "$TMP/cwd" && printf '{"base":"x"}' | DUTY_DIR="$TMP/nowhere" bash "$SHIM" --parse api -X PATCH repos/acme/app/pulls/3 --input - 2>&1 || echo pass)"
t parse-review-verdict pass "$(parse api repos/acme/app/pulls/3/reviews -X POST -f event=APPROVE)"
t parse-notifications pass "$(parse api -X PATCH notifications/threads/9)"
# What was piped in reaches the box's own gh whole when the shim does not
# map the command (review round 1, M2).
cat >"$TMP/realgh" <<'STUB'
#!/usr/bin/env bash
printf 'args:'; printf ' %s' "$@"; printf '\n'; od -An -c
STUB
chmod +x "$TMP/realgh"
through() { local in="$1"; shift; (cd "$TMP/cwd" && printf %b "$in" | CREW_GH_REAL="$TMP/realgh" DUTY_DIR="$TMP/nowhere" bash "$SHIM" "$@") 2>&1; }
want() { printf 'args: %s\n' "$1"; printf %b "$2" | od -An -c; }
t stdin-pr-create-label-whole "$(want 'pr create -t T -F - --label release' 'B\n\n')" "$(through 'B\n\n' pr create -t T -F - --label release)"
t stdin-comment-edit-last-whole "$(want 'pr comment 3 -F - --edit-last' 'c\n')" "$(through 'c\n' pr comment 3 -F - --edit-last)"
t stdin-graphql-whole "$(want 'api graphql --input -' '{"query":"q"}')" "$(through '{"query":"q"}' api graphql --input -)"
t stdin-review-post-whole "$(want 'api -X POST repos/acme/app/pulls/3/reviews --input -' '{"event":"COMMENT"}')" \
  "$(through '{"event":"COMMENT"}' api -X POST repos/acme/app/pulls/3/reviews --input -)"
t stdin-patch-other-keys-whole "$(want 'api -X PATCH repos/acme/app/pulls/3 --input -' '{"base":"x"}')" \
  "$(through '{"base":"x"}' api -X PATCH repos/acme/app/pulls/3 --input -)"
t stdin-buffer-gone 0 "$(find "${TMPDIR:-/tmp}" -maxdepth 1 -name 'crew-gh-stdin.*' -newer "$TMP/realgh" 2>/dev/null | grep -c .)"

# --- the whole way round ---------------------------------------------------------
CONF="$TMP/conf"
mkdir -p "$CONF/credentials/entries/gh--bot-one"
printf 'b1 claude builder creds=gh:bot-one\n' >"$CONF/fleet.roster"
printf 'HOST_MIRROR=1\nFLEET_REPO=acme/app\n' >"$CONF/fleet.conf"
printf 'ghp_MEMBER' >"$CONF/credentials/entries/gh--bot-one/secret"
printf 'svc=gh\nlogin=bot-one\n' >"$CONF/credentials/entries/gh--bot-one/meta"
export CREW_CONFIG_DIR="$CONF" CREW_FLOOR_STORE="$TMP/fleet.sqlite" PYTHONPATH="$ROOT/fleet-floor/server"
export CREW_BUS_POLL_S=0.2 CREW_BUS_RESCAN_S=1 CREW_GHREAD_GH="$TMP/ghbin/gh" CREW_PUSH_GITHUB="$GH"
export CREW_PUSH_PATH="$TMP/ghbin:/usr/local/bin:/usr/bin:/bin" CREW_PUSH_READY_RECHECK_S=0
DUTY="$TMP/duty-b1"
mkdir -p "$DUTY/bin" "$DUTY/conf" "$DUTY/.gh-shim"
for f in crew-push.sh crew-post.sh crew-outbox-watch.sh; do ln -s "$SHARED/bin/$f" "$DUTY/bin/$f"; done
ln -s "$SHARED/bin/crew-push.sh" "$DUTY/.gh-shim/git-remote-crew"
cp "$CONF/fleet.conf" "$DUTY/conf/fleet.conf"
printf 'BOT_AGENT=claude\nBOT_ROLES="builder"\n' >"$DUTY/conf/instance.conf"
cat >"$TMP/harness.py" <<'PY'
import os, sys, time
from floor import bus, hostpush
tmp, until, state = sys.argv[1], sys.argv[2], sys.argv[3]
hostpush.register()
hostpush.emit_command = lambda box, nonce: ["env", "DUTY_DIR=%s/duty-%s" % (tmp, box), "bash", "--noprofile",
                                            "--norc", "-c", hostpush.EMIT_SCRIPT, nonce]
real = hostpush.answer
hostpush.answer = lambda box, mid, msg, **k: real(box, mid, msg, mirror_base=state, fleet="f1", **k)
b = bus.Bus(members=lambda: ["b1"],
            command=lambda box: ["env", "DUTY_DIR=%s/duty-%s" % (tmp, box), "bash",
                                 "%s/duty-%s/bin/crew-outbox-watch.sh" % (tmp, box)],
            roles_for=lambda box: ["builder"], on_accept=[hostpush.on_message]).start()
deadline = time.time() + 150
while time.time() < deadline and not os.path.exists(until):
    time.sleep(0.2)
b.stop()
PY
python3 "$TMP/harness.py" "$TMP" "$TMP/done" "$STATE" 2>"$TMP/harness.err" &
harness=$!
git -C "$BOX" config crew.fork-upstream acme/app
git -C "$BOX" config crew.fork-repository bot-one/app
git -C "$BOX" config remote.fork.pushurl crew::bot-one/app
git -C "$BOX" fetch -q fork
inbox() { DUTY_DIR="$DUTY" PATH="$DUTY/.gh-shim:$PATH" CREW_PUSH_WAIT_S=60 "$@"; }
git -C "$BOX" checkout -qb feat-e2e
e1="$(commit e.txt e2e-one)"
out="$(inbox git -C "$BOX" push -u fork feat-e2e 2>&1)"; rc=$?
t e2e-git-push-lands "0 $e1" "$rc $(fork_sha feat-e2e)"
t e2e-tracking-set "fork/feat-e2e" "$(git -C "$BOX" rev-parse --abbrev-ref 'feat-e2e@{upstream}' 2>/dev/null)"
t e2e-said-through-host yes "$(grep -q 'pushed .* (through the host)' <<<"$out" && echo yes || echo "no: $out")"
t e2e-bundle-gone 0 "$(find "$DUTY/push" -name '*.bundle' 2>/dev/null | grep -c .)"
e2="$(commit e.txt e2e-two)"
out="$(inbox git -C "$BOX" push 2>&1)"; rc=$?
t e2e-plain-push-to-upstream "0 $e2" "$rc $(fork_sha feat-e2e)"
git -C "$BOX" commit -q --amend -m "amended"
e3="$(git -C "$BOX" rev-parse HEAD)"
inbox git -C "$BOX" push fork feat-e2e >/dev/null 2>&1; rc=$?
t e2e-non-ff-stopped-by-git "1 $e2" "$rc $(fork_sha feat-e2e)"
out="$(inbox git -C "$BOX" push --force-with-lease fork feat-e2e 2>&1)"; rc=$?
t e2e-force-with-lease "0 $e3" "$rc $(fork_sha feat-e2e)"
e4="$(commit secret.env "AWS=AKIA2E0A8F3B244C9986")"
out="$(inbox git -C "$BOX" push --no-verify fork feat-e2e 2>&1)"; rc=$?
t e2e-secret-refused-even-no-verify "1 $e3" "$rc $(fork_sha feat-e2e)"
t e2e-secret-said-by-gate yes "$(grep -q 'refused secrets' <<<"$out" && echo yes || echo "no: $out")"
# The refusal the sentinel raises is the HOST's record; the box's own line
# says it, but is not the one counted.
t e2e-secret-recorded-by-host 1 "$(python3 -c '
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
print(c.execute("SELECT COUNT(*) FROM duty_log WHERE box=? AND line LIKE ?",
                ("b1", "% PUSH REFUSED check=host-secrets %")).fetchone()[0])' "$TMP/fleet.sqlite" 2>&1)"
t e2e-secret-box-line-not-counted "0 1" "$(grep -c ' PUSH REFUSED ' "$DUTY/duty.log" 2>/dev/null) $(grep -c ' PUSH BLOCKED check=host-secrets ' "$DUTY/duty.log" 2>/dev/null)"
t e2e-secret-never-recorded 0 "$(grep -c 'AKIA' "$DUTY/duty.log" 2>/dev/null)"
t e2e-commits-kept "$e4" "$(git -C "$BOX" rev-parse HEAD)"
git -C "$BOX" reset -q --hard "$e3"
out="$(inbox bash "$SHARED/bin/crew-push.sh" -C "$BOX" feat-by-hand 2>/dev/null)"; rc=$?
t e2e-by-hand "0 pushed $e3 $e3" "$rc $out $(fork_sha feat-by-hand)"
t e2e-by-hand-tracking "$e3" "$(git -C "$BOX" rev-parse -q --verify refs/remotes/fork/feat-by-hand)"
out="$(inbox bash "$SHARED/bin/crew-push.sh" -C "$BOX" main 2>/dev/null)"; rc=$?
t e2e-default-branch-refused "1 refused host" "$rc $(cut -d: -f1 <<<"$out")"
t e2e-emit-bad-nonce 2 "$(DUTY_DIR="$DUTY" bash "$SHARED/bin/crew-push.sh" --emit ../x 2>/dev/null; echo $?)"
t e2e-emit-none 3 "$(DUTY_DIR="$DUTY" bash "$SHARED/bin/crew-push.sh" --emit "$NONCE" 2>/dev/null; echo $?)"
# The box waits longer than the host's whole deadline (review round 1, M4).
wait_default="$(grep -m1 "^WAIT_S=" "$SHARED/bin/crew-push.sh" | tr -cd "0-9")"
host_deadline="$(python3 -c 'from floor import hostpush; print(hostpush.HOST_DEADLINE_S)')"
t box-waits-past-the-host-deadline yes "$([ "${wait_default:-0}" -gt "${host_deadline:-99999}" ] && echo yes || echo "no: $wait_default <= $host_deadline")"
# A tag is never pushed through the host, nor as a branch named after it.
git -C "$BOX" tag v1
out="$(inbox git -C "$BOX" push fork v1 2>&1)"; rc=$?
t e2e-tag-refused "1 none none" "$rc $(fork_sha refs/tags/v1) $(git --git-dir="$GH/bot-one/app.git" rev-parse -q --verify refs/tags/v1 || echo none)"
t e2e-tag-says-why yes "$(grep -q 'the host pushes branches only' <<<"$out" && echo yes || echo "no: $out")"
git -C "$BOX" tag -d v1 >/dev/null
# The box believes only a `pushed` of its own head, and past its wait says
# the outcome is unknown, never "nothing was pushed".
FB="$TMP/fakebin" FD2="$TMP/duty-fake"
mkdir -p "$FB" "$FD2"
cp "$SHARED/bin/crew-push.sh" "$FB/"
cat >"$FB/crew-post.sh" <<'STUB'
#!/usr/bin/env bash
id="fake$RANDOM$RANDOM"; mkdir -p "$DUTY_DIR/inbox/new"
[ ! -f "$DUTY_DIR/fake.reply" ] || cp "$DUTY_DIR/fake.reply" "$DUTY_DIR/inbox/new/$id.reply"
echo "$id"
STUB
chmod +x "$FB/crew-post.sh"
printf '{"outcome":"pushed","sha":"%s"}\n' "$ZERO" >"$FD2/fake.reply"
out="$(DUTY_DIR="$FD2" bash "$FB/crew-push.sh" -C "$BOX" feat-fake 2>&1)"; rc=$?
t helper-pushed-another-sha-not-believed 1 "$rc"
t helper-pushed-another-sha-said yes "$(grep -q "not $(git -C "$BOX" rev-parse HEAD)" <<<"$out" && echo yes || echo "no: $out")"
t helper-pushed-another-sha-no-tracking none "$(git -C "$BOX" rev-parse -q --verify refs/remotes/fork/feat-fake || echo none)"
rm -f "$FD2/fake.reply"
out="$(DUTY_DIR="$FD2" CREW_PUSH_WAIT_S=1 bash "$FB/crew-push.sh" -C "$BOX" feat-fake 2>&1)"; rc=$?
t helper-no-answer-unknown "1 yes no" "$rc $(grep -q 'whether the push landed is unknown' <<<"$out" && echo yes || echo no) $(grep -q 'Nothing was pushed' <<<"$out" && echo yes || echo no)"
# The pre-push hook: a crew:: push is the host's to gate; a push straight
# to the member's fork goes through the host; anywhere else is refused.
HOOK=(bash "$SHARED/bin/push-gate.sh" --hook pre-push "$TMP/nohooks")
hook() { (cd "$BOX" && DUTY_DIR="$DUTY" CONF_DIR="$DUTY/conf" CREW_PUSH_WAIT_S=60 "${HOOK[@]}" "$@"); }
e5="$(commit e.txt e2e-five)"
t hook-crew-url-passes 0 "$(hook fork crew::bot-one/app <<<"refs/heads/feat-e2e $e5 refs/heads/feat-e2e $e3" >/dev/null 2>&1; echo $?)"
t hook-crew-url-sends-nothing "$e3" "$(fork_sha feat-e2e)"
out="$(hook https://github.com/bot-one/app.git https://github.com/bot-one/app.git <<<"refs/heads/feat-e2e $e5 refs/heads/feat-e2e $e3" 2>&1)"; rc=$?
t hook-direct-redirected "1 $e5" "$rc $(fork_sha feat-e2e)"
t hook-direct-says-landed yes "$(grep -q 'pushed through the host: feat-e2e' <<<"$out" && echo yes || echo "no: $out")"
# Several branches, one refused after another landed: said exactly.
e6="$(commit e.txt e2e-six)"
out="$(hook https://github.com/bot-one/app.git https://github.com/bot-one/app.git \
  <<<"refs/heads/feat-e2e $e6 refs/heads/feat-e2e $e5
refs/tags/v2 $e6 refs/tags/v2 $ZERO" 2>&1)"; rc=$?
t hook-partial-first-landed "1 $e6" "$rc $(fork_sha feat-e2e)"
t hook-partial-said yes "$(grep -q 'pushed through the host: feat-e2e. Then refused: the host pushes branches only' <<<"$out" && echo yes || echo "no: $out")"
t hook-partial-never-nothing-sent 0 "$(grep -c 'Nothing was sent' <<<"$out")"
out="$(hook https://github.com/acme/app.git https://github.com/acme/app.git <<<"refs/heads/x $e5 refs/heads/x $ZERO" 2>&1)"; rc=$?
t hook-elsewhere-refused "1 none" "$rc $(git --git-dir="$GH/acme/app.git" rev-parse -q --verify refs/heads/x || echo none)"
t hook-elsewhere-says-why yes "$(grep -q 'only to your fork' <<<"$out" && echo yes || echo "no: $out")"
# The repository's own pre-push hook still runs on a crew:: push.
mkdir -p "$TMP/ownhooks"
printf '#!/bin/sh\ntouch "%s/chained"\nexit 3\n' "$TMP" >"$TMP/ownhooks/pre-push"
chmod +x "$TMP/ownhooks/pre-push"
git -C "$BOX" config core.hooksPath "$TMP/ownhooks"
rc="$(hook fork crew::bot-one/app <<<"refs/heads/feat-e2e $e6 refs/heads/feat-e2e $e5" >/dev/null 2>&1; echo $?)"
t hook-crew-url-chains-own-hook "3 yes" "$rc $([ -f "$TMP/chained" ] && echo yes || echo no)"
git -C "$BOX" config --unset core.hooksPath
# A member of another role pushes from the box, through the box's checks (H1).
printf 'BOT_AGENT=claude\nBOT_ROLES="triage"\n' >"$DUTY/conf/instance.conf"
out="$(hook https://github.com/bot-one/app.git https://github.com/bot-one/app.git <<<"refs/heads/feat-e2e $e6 refs/heads/feat-e2e $e5" 2>&1)"
t hook-not-a-builder-not-redirected 0 "$(grep -c 'through the host' <<<"$out")"
t hook-not-a-builder-checks-run yes "$(grep -q 'crew push gate' <<<"$out" && echo yes || echo "no: $out")"
printf 'BOT_AGENT=claude\nBOT_ROLES="builder"\n' >"$DUTY/conf/instance.conf"
printf 'HOST_MIRROR=\n' >"$DUTY/conf/fleet.conf"
out="$(hook fork crew::bot-one/app <<<"refs/heads/feat-e2e $e5 refs/heads/feat-e2e $e3" 2>&1)"
t hook-switch-off-checks-run yes "$(grep -q 'crew push gate' <<<"$out" && echo yes || echo "no: $out")"
: >"$TMP/done"
wait "$harness"
t e2e-harness-quiet "" "$(grep -E 'Traceback|Error' "$TMP/harness.err" | head -3)"

suite_finish
