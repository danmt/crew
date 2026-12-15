# shellcheck shell=bash
# secrets-gate.sh: the secrets gate and the push gate (#993, #1006, #1070), moved
# verbatim out of duty-builder.sh (#1085). duty-builder.sh sources this file at
# the position the gate stood, so its top-level WT_* assembly runs in the same order.

# --- the secrets gate (#993 r2, r3) ------------------------------------------
#
# A wip/ ref goes to the bot's remote, and that is often a PUBLIC fork. The
# capture is `add -A` filtered only by .gitignore, so an untracked .env.local
# or .npmrc not in it would ride along. Before any push, what the push would
# publish is read twice:
#
#   - its NEW paths (untracked, or added since HEAD) against the shapes
#     secrets live in (_wt_secret_path), and
#   - every added line, binary files and files a .gitattributes marks -diff
#     included (--text, no textconv, no attributes file of the box's), against
#     the shapes tokens take: WT_TOKEN_RE, and WT_TOKEN_RE_I for the ones
#     keyed by a name (an AWS secret, an npm auth value, a docker auth). Each
#     shape starts at its prefix and needs the length a real one has, so a
#     doc saying "ghp_…" is not one; the `sk-` shape is the exception that
#     reads what precedes it too (below). A match that is plainly a
#     placeholder is skipped (_wt_token_fake): one or two distinct characters
#     after the prefix, a placeholder word as the WHOLE body
#     (_wt_placeholder_word: x…, fake, example, dummy, placeholder, changeme,
#     redacted, your_token…), or AWS's documented example key. A word merely
#     inside a body (`sk-proj-SAMPLEkey…`) never makes it one.
#
# There is no in-tree allow list, by design: a review checkout holds code a
# PR wrote, and a file in it could exempt itself.
#
# A hit is never pushed: the preservation fails, which is what keeps the
# builder's release from forcing the tree away and a deep sleep from taking
# the box. The hit is named by PATH only — the secret itself is never printed.
#
# The `sk-` shape (OpenAI, Anthropic, and the providers that copy it) is
# the one a word can hold (`task-`, `disk-`, `mask-`), so it is read three
# ways (#1070):
#
#   - WT_SK_ANCHORED: `sk-` after the line's start or a character that is
#     not a letter, digit, `_` or `-`, with a 20-character body;
#   - WT_SK_ESCAPED: `sk-` right after an escape or an encoding
#     (WT_SK_ESC: a backslash escape `\n \r \t \f \b \v \0`, a 3-digit
#     octal `\012`, `\uXXXX`, `\UXXXXXXXX`, `\xXX`, each also with the
#     backslash URL-encoded (`%5Cn`); `%XX` and `%25XX`; quoted-printable
#     `=XX`; and an ANSI code's `[…m` or `[…K`, colon parameters too, which
#     `\u001b`, `\033` and a raw ESC all end in), with the anchored rule's
#     own 20-character floor: what precedes is not a word there, so a
#     word's argument does not apply. Its first 20 characters are not
#     lower-case kebab (r2, C8): no `-` in them, or a capital, so a Windows
#     path's `\tsk-forensics-toolkit` or `\nsk-deployment-runner-2024` is a
#     name; a 32-hex key has no `-`, and a 22-character url-safe one a
#     capital or no `-` but for odds of 3e-6. Or a kind (WT_SK_KINDS),
#     whose own `proj-` is kebab, then a run of 20 with no `-` starting in
#     its first 64 (r3): `\bsk-admin-tools-for-windows-x` is a name, a
#     lower-case kind key a key (a random 95 of [a-z0-9_-] has no such run
#     at odds of 4e-3, and a real one has capitals, WT_SK_GLUED's);
#   - WT_SK_GLUED: `sk-` after anything at all (`KEYsk-`), read by the
#     key's own structure, at least WT_SK_GLUED_MIN characters that no word
#     or hash has:
#       - a kind a real key names (WT_SK_KINDS), then a capital within its
#         first 64 characters, with 39 or more from the capital on (kebab
#         is lower case, so `task-proj-setup-…` is a word);
#       - OpenRouter's `or-v<digit>-` and 64 hex digits;
#       - letters and digits alone (a kebab word has a `-` every few
#         letters), 40 or more, mixed case: a lower-case letter next to a
#         capital (`aB` or `Ab`) within the first 64, so a hex hash
#         (`task-<sha1>`, `disk-<sha256>`) and an all-capitals run are not
#         keys. Real keys run 48 (OpenAI's legacy), 95 (Anthropic) and 150+
#         (OpenAI's `proj`) characters of random case.
#
# Kept out on purpose: a 32-hex or a 22-character key glued to a word or a
# digit (`KEYsk-<32 hex>`), which is a `task-<md5>` name as often as a key;
# and a bare body glued to a word with no case switch (all lower case,
# `x_sk-<64 lower>`), which is a word's or a hash's shape (r2, C6).
#
# Bounds (#1070 r1, M1): the scan (_wt_scan_tagged) and _wt_line_secret
# read these with `grep -o`, which, on a line the DFA passes, runs the
# regex matcher from every start in turn, so a class
# that loops BEFORE something a match still needs is bounded ({0,63}):
# unbounded, a line of `sk-proj-` repeated ran it to the line's end from
# every start (1 MiB, 6 minutes). A class that ends an alternative only
# extends a match that has already succeeded, and the next start is past it.
WT_SK_KINDS='(proj|svcacct|admin|None|ant-[a-z]{2,8}[0-9]{2})-'
WT_SK_GLUED_MIN=40
WT_SK_ESC='((\\|%5[Cc])([nrtfbv0]|[0-3][0-7]{2}|u[0-9A-Fa-f]{4}|U[0-9A-Fa-f]{8}|x[0-9A-Fa-f]{2})|%(25)?[0-9A-Fa-f]{2}|=[0-9A-F]{2}|\[[0-9;:]{0,31}[mK])'
WT_SK_ANCHORED='(^|[^A-Za-z0-9_-])sk-[A-Za-z0-9_-]{20,}'
# The escaped body: 20 or more whose first 20 have no `-`, or a capital,
# one alternative an offset of the capital.
WT_SK_ESC_BODY='[A-Za-z0-9_]{20}[A-Za-z0-9_-]*'
for ((_wt_i = 0; _wt_i < 20; _wt_i++)); do
  WT_SK_ESC_BODY+="|[A-Za-z0-9_-]{$_wt_i}[A-Z][A-Za-z0-9_-]{$((19 - _wt_i)),}"
done
# Or a kind (WT_SK_KINDS), then a run of 20 with no `-` starting within the
# body's first 64 (#1070 r3, the C8 regression): a kind's own `proj-` or
# `ant-api03-` is kebab, and a lower-case kind key after an escape is a key;
# `\bsk-admin-tools-for-windows-x` has no such run, and is a name.
WT_SK_ESC_KIND="${WT_SK_KINDS}[A-Za-z0-9_-]{0,63}[A-Za-z0-9_]{20}[A-Za-z0-9_-]*"
WT_SK_ESCAPED="${WT_SK_ESC}sk-($WT_SK_ESC_BODY|$WT_SK_ESC_KIND)"
# The bare body's rule spelt in ERE: a case switch at offset i (i before it,
# 2 in it) and the body at least WT_SK_GLUED_MIN long, one alternative an
# offset up to where the switch alone reaches the floor, then any offset
# up to 62.
WT_SK_BARE=""
for ((_wt_i = 0; _wt_i <= WT_SK_GLUED_MIN - 3; _wt_i++)); do
  WT_SK_BARE+="${WT_SK_BARE:+|}[A-Za-z0-9]{$_wt_i}([a-z][A-Z]|[A-Z][a-z])[A-Za-z0-9]{$((WT_SK_GLUED_MIN - 2 - _wt_i)),}"
done
WT_SK_BARE+="|[A-Za-z0-9]{$((WT_SK_GLUED_MIN - 2)),62}([a-z][A-Z]|[A-Z][a-z])[A-Za-z0-9]*"
unset _wt_i
WT_SK_GLUED="sk-(${WT_SK_KINDS}[a-z0-9_-]{0,63}[A-Z][A-Za-z0-9_-]{$((WT_SK_GLUED_MIN - 1)),}|or-v[0-9]-[0-9a-f]{64}|$WT_SK_BARE)"
_wt_i='gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|npm_[A-Za-z0-9]{36}|'"$WT_SK_ANCHORED|"
_wt_j="|$WT_SK_GLUED"'|[sr]k_(live|test)_[0-9A-Za-z]{20,}|xox[baprs]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|glpat-[0-9A-Za-z_-]{20,}|hooks\.slack\.com/services/[A-Za-z0-9/]{20,}|-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----'
WT_TOKEN_RE="$_wt_i$WT_SK_ESCAPED$_wt_j"
# The scan's `grep -o` reads WT_TOKEN_RE as two (#1070 r4, N2): the escaped
# kind rule on its own (WT_TOKEN_RE_KIND), and everything else
# (WT_TOKEN_RE_SCAN). Together, in one regex, the matcher that finds each
# match's bounds kept a state for each mix of the kind's 64 offsets and the
# capital's 20 it met, for as long as its grep ran: 1,900 real-shape kind
# keys after escapes took 537 MiB, 20,000 took 3.7 GiB and two minutes.
# Apart, each grep holds what it did before the rule (115 MiB, 3 s, for the
# 20,000). A kind key the two both match is one match, said twice: the
# scan weighs it once.
WT_TOKEN_RE_SCAN="$_wt_i${WT_SK_ESC}sk-($WT_SK_ESC_BODY)$_wt_j"
WT_TOKEN_RE_KIND="${WT_SK_ESC}sk-$WT_SK_ESC_KIND"
unset _wt_i _wt_j
# The shapes keyed by a name, read case-insensitively. Each is `name, then the
# value`, and the value is always the LAST parenthesised group: that group is
# what the placeholder test weighs, whole — never a cut inside it (#993 r4).
WT_KEYED_RES=(
  'aws[A-Za-z0-9_.-]{0,30}["'"'"']?[[:space:]]*[=:][[:space:]]*["'"'"']?([A-Za-z0-9/+]{40})([^A-Za-z0-9/+]|$)'
  '(_authtoken|npmauthtoken|_auth|_password)["'"'"']?[[:space:]]*[=:][[:space:]]*["'"'"']?([^[:space:]"'"'"'$]{8,})'
  '"auths"[[:space:]]*:[[:space:]]*\{.*"auth"[[:space:]]*:[[:space:]]*"([A-Za-z0-9+/=]{8,})"'
  '"auth"[[:space:]]*:[[:space:]]*"([A-Za-z0-9+/=]{8,})"'
)
WT_TOKEN_RE_I="$(IFS='|'; printf '%s' "${WT_KEYED_RES[*]}")"
# The scan reads WT_TOKEN_RE with one `grep -o` over its `<tab>LINE`s
# (_wt_scan_tagged, #1070 r2): the tab stands for the character before a
# line's first, so WT_SK_ANCHORED matches at a line's start too (#1024 PR 2
# r5, M1), and a kebab line (`task-…`, `disk-…`, `mask-…`) matches no shape:
# grep's DFA passes it over, and bash never sees it (r6, L1).
# WT_SCAN_MAX_LINE — the longest line the scan hands bash's own regex
# (_wt_line_keyed_secret). A longer one is weighed through grep, each match
# on its own, and a match longer than this is a hit: fail-closed, never a
# regex left to run quadratic over a line of MiBs (#1024 PR 2 r5, L6).
WT_SCAN_MAX_LINE=16384
# The shortest line any shape above can match is 14 bytes (`_auth=` and an
# 8-byte value): an added line shorter than WT_SCAN_MIN_LINE holds no token,
# and the scan never writes it out (#1024 PR 2 r4, H1: a file of empty lines
# is not copied, line for line, into the gate's scratch). A new, shorter
# shape lowers this with it.
WT_SCAN_MIN_LINE=12

# WT_SCAN_GIT — how every scan runs git (#1006 r4). A repository's own
# config is the session's to write, and some of it changes what log and diff
# print: log.showRoot=false hides a root commit's whole diff, a diff prefix
# or diff.relative renames or drops paths, a color or an output encoding
# rewrites the bytes, mailmap rewrites authors. Each is pinned here, beside
# the flags the commands pass (--no-renames, --text, --no-textconv,
# --no-ext-diff, --no-color). A replace ref is what a scan must not see
# through either: a push sends the real objects, never a replacement, so a
# `refs/replace/<commit>` must not show a clean one. Grafts are left as git
# reads them (a push walks them too), and the push gate blocks a repository
# that has any (#1006 r5).
WT_SCAN_GIT=(env GIT_NO_REPLACE_OBJECTS=1 git
  -c core.quotepath=off -c core.attributesFile=/dev/null -c core.useReplaceRefs=false
  -c log.showRoot=true -c log.mailmap=false -c log.follow=false -c log.showSignature=false
  -c diff.noprefix=false -c diff.mnemonicPrefix=false -c diff.srcPrefix=a/ -c diff.dstPrefix=b/
  -c diff.relative=false -c diff.renames=false -c color.ui=never -c color.diff=never
  -c i18n.logOutputEncoding=UTF-8 -c advice.graftFileDeprecated=false)

# _wt_tag_commits GIT… — stdin is commit ids, one per line; prints each
# commit object as git stores it, its lines tagged for _wt_scan_tagged (a tag
# line, then the lines under it): the author and committer idents, every
# other header (an extra header, a signature, the encoding), and the
# message, whatever encoding the object claims (#1006 r5). One `cat-file
# --batch` pass for them all (#1006 r6): each object is `<id> <type>
# <size>`, then size bytes, then a newline.
# rc 0 only when cat-file exited 0 AND every id asked for came back whole
# (#1006 r7): a batch that dies part-way, or an object it calls missing,
# fails the read, and the caller says so instead of passing what it missed.
_wt_tag_commits() {
  local ids n
  ids="$(grep -E '^[0-9a-f]{40,64}$')"
  [ -n "$ids" ] || return 0
  # Through pipes, never a here-string's temporary file: the host's gate
  # holds its disk for two scratch files, not three (round 5, L3).
  n="$(printf '%s\n' "$ids" | grep -c .)"
  { printf '%s\n' "$ids" | "$@" cat-file --batch 2>/dev/null; printf '\ncrew-batch-rc %s\n' "$?"; } | LC_ALL=C awk -v want="$n" '
    need <= 0 && /^crew-batch-rc [0-9]+$/ { done = 1; rc = $2 + 0; next }
    need <= 0 && NF == 3 && $1 ~ /^[0-9a-f]+$/ && $3 ~ /^[0-9]+$/ {
      got++; s = substr($1, 1, 12); need = $3 + 0; h = 0; isc = ($2 == "commit"); last = ""; next }
    need <= 0 { next }
    { need -= length($0) + 1
      if (!isc) next
      if (h == 0 && $0 == "") { h = 1; next }
      if (h) tg = "commit message " s
      else if ($0 ~ /^(author|committer) /) tg = "author or committer " s
      else tg = "commit header " s
      if (tg != last) { print tg; last = tg }
      print "\t" $0 }
    END { exit (!done || rc != 0 || need > 0 || got != want + 0) ? 3 : 0 }'
}

# _wt_secret_path PATH — 0 when PATH (repo-relative) is a place secrets live.
_wt_secret_path() {
  local p="${1,,}" b
  b="${p##*/}"
  case "/$p" in */.ssh/*|*/.aws/*|*/.config/gh/*|*/.docker/config.json|*/.kube/config) return 0 ;; esac
  case "$b" in
    .env.example|.env.sample|.env.template) return 1 ;;
    .env*|*.pem|*.key|*.p12|*.pfx|*.jks|*.keystore|id_rsa*|id_dsa*|id_ed25519*|id_ecdsa*|.npmrc|.yarnrc.yml|.netrc|.pypirc|.pgpass|*.tfvars|*credentials*|*.kdbx) return 0 ;;
  esac
  return 1
}

# _wt_placeholder_word BODY — 0 when BODY is, whole, a placeholder word.
_wt_placeholder_word() {
  local b="${1,,}"
  [[ "$b" =~ ^(x+|fake|example|dummy|placeholder|changeme|redacted|your[_-]?(token|key|secret)[_a-z]*)$ ]]
}

# _wt_token_fake MATCH — 0 when a prefix-shaped MATCH (WT_TOKEN_RE) is plainly
# a placeholder. Its body (after the prefix) weighs: one or two distinct
# characters (`ghp_000…`, `sk-XXXX…`), a placeholder word as the whole body,
# or one of AWS's documented example keys (`AKIA` + 9 + `EXAMPLE`). A word merely inside a random body never
# makes it fake, and a private key block never is one.
#
# Bash alone, no fork (#1070 r2, C3): the gate weighs every distinct match,
# and a fork pipeline here cost milliseconds a match. Only bash's regex
# (linear here: a prefix, or one bracket searched for), never a `${v//…}`
# (quadratic in bash on a 16 KiB value).
_wt_token_fake() {
  local v="$1" c1 c2 LC_ALL=C
  case "$v" in *PRIVATE\ KEY*) return 1 ;; esac
  # Past what a line may hand bash whole, never weighed: real (r5, L6).
  [ "${#v}" -le "$WT_SCAN_MAX_LINE" ] || return 1
  # AWS's documented example keys (AKIA…EXAMPLE), and only those (#993 r5).
  [[ "$v" =~ AKIA[0-9A-Z]{9}EXAMPLE ]] && return 0
  # An escape before `sk-` (WT_SK_ESCAPED) is not the key's, nor is a kind
  # (`proj-`, `ant-oat01-`, `or-v1-`) or a bare `ant-`.
  [[ "$v" =~ ^${WT_SK_ESC}sk- ]] && v="sk-${v:${#BASH_REMATCH[0]}}"
  [[ "$v" =~ ^[^A-Za-z0-9]+ ]] && v="${v:${#BASH_REMATCH[0]}}"
  [[ "$v" =~ ^(gh[pousr]_|github_pat_|npm_|sk-${WT_SK_KINDS}|sk-or-v[0-9]-|sk-ant-|sk-|[sr]k_(live|test)_|xox[baprs]-|glpat-|AKIA|AIza|hooks\.slack\.com/services/) ]] \
    && v="${v:${#BASH_REMATCH[0]}}"
  _wt_placeholder_word "$v" && return 0
  # One or two distinct characters, `_=+/-` aside: the first one, the first
  # other one, and then none a third.
  [[ "$v" =~ [^_=+/-] ]] || return 0
  c1="${BASH_REMATCH[0]}"
  [[ "$c1" == [A-Za-z0-9] ]] || return 1 # a body of letters and digits; anything else is weighed real
  [[ "$v" =~ [^_=+/${c1}-] ]] || return 0
  c2="${BASH_REMATCH[0]}"
  [[ "$c2" == [A-Za-z0-9] ]] || return 1
  ! [[ "$v" =~ [^_=+/${c1}${c2}-] ]]
}

# _wt_value_fake VALUE — 0 when a keyed VALUE (the value group of a
# WT_KEYED_RES shape, whole) is plainly a placeholder: empty, one character
# repeated (base64 padding aside), or a placeholder word as the whole value.
# No distinct-character count: a real base64 value can look plain.
_wt_value_fake() {
  local v="$1" c1 LC_ALL=C
  while [ "${v%=}" != "$v" ]; do v="${v%=}"; done # trailing padding only
  [ -n "$v" ] || return 0
  _wt_placeholder_word "$v" && return 0
  # One character repeated, with no fork (as _wt_token_fake).
  c1="${v:0:1}"
  [[ "$c1" == [A-Za-z0-9] ]] || return 1 # anything else is weighed real
  ! [[ "$v" =~ [^$c1] ]]
}

# _wt_line_secret LINE — 0 when LINE holds a token that is not plainly a
# placeholder. Each match is weighed on its own: one real token on a line is
# a hit, whatever placeholder or label sits beside it. The same match twice
# is weighed once (#1070: a 1 MiB line of one placeholder, repeated, was
# weighed 20,000 times, for minutes). rc 0 a token · 1 none · 2 the read
# failed (a grep or awk that died, said on stderr; #1070 r2, C1): the
# caller fails closed. The scan (_wt_scan_tagged) weighs its lines in one
# pass of its own; this one is a line's (the tests', a name's).
_wt_line_secret() {
  local m rc=""
  while IFS= read -r m; do
    case "$m" in $'\001rc '*) rc="${m#$'\001rc '}"; continue ;; esac
    [ -n "$m" ] || continue
    _wt_token_fake "$m" || return 0
  done < <(printf '%s\n' "$1" | LC_ALL=C grep -oaE -- "$WT_TOKEN_RE" | LC_ALL=C awk '!seen[$0]++'
    printf '\001rc %s %s\n' "${PIPESTATUS[1]}" "${PIPESTATUS[2]}")
  _wt_read_ok "the secrets gate's grep, awk" "$rc" || return 2
  _wt_line_keyed_secret "$1"
}

# _wt_read_ok WHAT "GREP-RC [STAGE-RC…]" — 0 when a scan's read ended as
# it should: its grep found or did not find (0, 1), and every later stage
# exited 0. Else says so on stderr, naming WHAT, and returns 1: an empty
# status (the reader died before it said one) is a failure too.
_wt_read_ok() {
  local -a st
  read -ra st <<<"$2"
  if [ "${#st[@]}" -ge 1 ] && [[ "${st[0]}" =~ ^[01]$ ]]; then
    local x ok=1
    for x in "${st[@]:1}"; do [ "$x" = 0 ] || ok=0; done
    [ "$ok" -eq 0 ] || return 0
  fi
  printf 'secrets gate: %s failed (exit status: %s); the push is refused, unscanned\n' "$1" "${2:-none}" >&2
  return 1
}

# _wt_line_keyed_secret LINE [name] — 0 when LINE holds a value one of the
# WT_KEYED_RES shapes keys by a name, and the value is not plainly a
# placeholder. With `name` (a ref or file name), the value must also look
# like a secret: 8 or more characters with a digit, an upper- and a
# lower-case letter, so `user_password=reset-flow` is a branch (#1006 r5).
#
# A line longer than WT_SCAN_MAX_LINE is never matched whole by bash's regex
# (#1024 PR 2 r5, L6: one keyed line of 10 MiB ran for hours): grep finds
# each match (linear), and each is weighed on its own as below; a match
# itself past WT_SCAN_MAX_LINE is a hit, unweighed. The `"auths": {…}`
# shape is left to the `"auth"` one there: every value it names is one of
# `"auth"`'s, and its `.*` would make the match the whole line. rc 0 a
# value · 1 none · 2 such a grep failed (_wt_read_ok; #1070 r2, C1).
_wt_line_keyed_secret() {
  local line="$1" mode="${2:-}" m rest re matched long=0 keyed_hit keyed_rc
  local had_nocase=0
  [ "${#line}" -le "$WT_SCAN_MAX_LINE" ] || long=1
  shopt -q nocasematch && had_nocase=1
  shopt -s nocasematch
  for re in "${WT_KEYED_RES[@]}"; do
    if [ "$long" -eq 1 ]; then
      case "$re" in '"auths"'*) continue ;; esac
      keyed_rc=""
      while IFS= read -r keyed_hit; do
        if [ "$keyed_hit" = $'\001long' ]; then
          [ "$had_nocase" -eq 1 ] || shopt -u nocasematch
          return 0
        fi
        case "$keyed_hit" in $'\001rc '*) keyed_rc="${keyed_hit#$'\001rc '}"; continue ;; esac
        [[ "$keyed_hit" =~ $re ]] || continue
        case "$re" in aws*) m="${BASH_REMATCH[1]}" ;; *) m="${BASH_REMATCH[${#BASH_REMATCH[@]}-1]}" ;; esac
        if ! _wt_value_fake "$m" && { [ "$mode" != name ] || _wt_name_value_real "$m"; }; then
          [ "$had_nocase" -eq 1 ] || shopt -u nocasematch
          return 0
        fi
      done < <(printf '%s\n' "$line" | LC_ALL=C grep -oaiE -- "$re" \
        | LC_ALL=C awk -v max="$WT_SCAN_MAX_LINE" 'length($0) > max + 0 { print "\001long"; exit } !seen[$0]++'
        printf '\001rc %s %s\n' "${PIPESTATUS[1]}" "${PIPESTATUS[2]}")
      # The awk's early exit (a match past the cap) said `long` above and
      # returned; reaching here, every stage ran to its end.
      if ! _wt_read_ok "the secrets gate's keyed grep, awk" "$keyed_rc"; then
        [ "$had_nocase" -eq 1 ] || shopt -u nocasematch
        return 2
      fi
      continue
    fi
    rest="$line"
    while [[ "$rest" =~ $re ]]; do
      # The value group is the last one that matched something; the AWS
      # shape's trailing group is its delimiter, so take the one before.
      case "$re" in aws*) m="${BASH_REMATCH[1]}" ;; *) m="${BASH_REMATCH[${#BASH_REMATCH[@]}-1]}" ;; esac
      matched="${BASH_REMATCH[0]}" # the check below runs its own =~
      if ! _wt_value_fake "$m" && { [ "$mode" != name ] || _wt_name_value_real "$m"; }; then
        [ "$had_nocase" -eq 1 ] || shopt -u nocasematch
        return 0
      fi
      rest="${rest#*"$matched"}"
    done
  done
  [ "$had_nocase" -eq 1 ] || shopt -u nocasematch
  return 1
}

# _wt_scan_tagged FILE — FILE holds blocks: a TAG line (never starting with
# a tab), then the lines under it, each `<tab>LINE`; prints each TAG with a
# line under it that holds a real token, once. A tag is written once per
# block, never once per line (#1024 PR 2 r4, H1: a path thousands of bytes
# long, repeated on every line of a file of empty lines, filled the host's
# disk from a bundle of a few KiB). Lines are read byte for byte (LC_ALL=C):
# under a UTF-8 locale bash's `read` drops a line that ends in an incomplete
# multibyte sequence, which is about every other line of a binary file
# (#1006 r3). A last line with no newline is read too. Nothing is written to
# disk.
#
# ONE PASS A SHAPE, NOT A GREP A LINE (#1070 r2, C3). Three greps read FILE
# once each, by line number: the tags (`-v ^<tab>`), every token match on
# every line (`-o`, its numbers made `N.5` so a line's matches sort after
# a tag on the same line, which are dropped), and the lines a keyed shape
# may be on. They are merged in FILE's order, a block's repeats dropped by
# awk (r3: bash's `read` a line cost 22 s for 8 MiB of one placeholder
# line, 1 s with them dropped), and each distinct match in a block is
# weighed in bash with no fork (_wt_token_fake); a keyed line by
# _wt_line_keyed_secret. A grep a weighed line cost about 9 ms, and 26,000
# distinct placeholder lines held a host's push worker past its 600 s.
# What bash still reads a line at a time (a push of many distinct
# placeholders, or many small blocks) is bounded on the host by the gate's
# own time (push-recv.sh, step 5), never by the run's deadline.
#
# FAIL-CLOSED (#1070 r2, C1). Each reader's exit status comes down the same
# stream, as a last line no FILE line can be (a line number of 19 digits),
# and the weigher's own failures with them; the stages after are checked by
# the last one, which wants the weigher's `done` line. Any grep that did
# not end in "found" or "not found" (0, 1), any other stage that failed or
# died, or a weigh that could not finish, is rc 3, said on stderr: the
# caller refuses the push as unscanned, never clean (a prefilter grep that
# ran out of memory used to drop every later line silently). rc 0 read whole.
WT_SCAN_RC_KEY=1000000000000000000 # 19 digits, and bash's arithmetic holds it
WT_SCAN_DEDUPE=65536
_wt_scan_tagged() {
  {
    LC_ALL=C sort -m -t: -k1,1n \
      <(LC_ALL=C grep -nav -- "^	" "$1"; printf '%s:tags %s\n' "$((WT_SCAN_RC_KEY + 1))" "$?") \
      <(LC_ALL=C grep -noaE -- "$WT_TOKEN_RE_SCAN" "$1" | LC_ALL=C sed 's/^\([0-9]*\):/\1.5:/'
        printf '%s:matches %s %s\n' "$((WT_SCAN_RC_KEY + 2))" "${PIPESTATUS[0]}" "${PIPESTATUS[1]}") \
      <(LC_ALL=C grep -noaE -- "$WT_TOKEN_RE_KIND" "$1" | LC_ALL=C sed 's/^\([0-9]*\):/\1.5:/'
        printf '%s:kinds %s %s\n' "$((WT_SCAN_RC_KEY + 6))" "${PIPESTATUS[0]}" "${PIPESTATUS[1]}") \
      <(LC_ALL=C grep -naiE -- "^	.*($WT_TOKEN_RE_I)" "$1"; printf '%s:keyed %s\n' "$((WT_SCAN_RC_KEY + 3))" "$?")
    printf '%s:merge 1 %s\n' "$((WT_SCAN_RC_KEY + 4))" "$?"
  } | {
    # The same match, or keyed line, twice in a block is dropped here, before
    # bash reads it (#1070 r3, C3): bash's `read` costs about as much a line
    # as awk does a MiB, and a file of one placeholder line repeated is all
    # repeats. As the weigher's own `seen`, a block at a time (a hit is its
    # tag's), and the matches on a tag's own line are not counted (the
    # weigher skips them); at most WT_SCAN_DEDUPE remembered a block, each
    # at most 1 KiB. Its status follows, as a reader's.
    LC_ALL=C awk -v cap="$WT_SCAN_DEDUPE" '
      { i = index($0, ":"); k = substr($0, 1, i - 1) }
      length(k) == 19 { print; next }
      k ~ /\.5$/ { if (substr(k, 1, length(k) - 2) == tn) next; key = "m" substr($0, i + 1) }
      k !~ /\.5$/ { if (substr($0, i + 1, 1) != "\t") { tn = k; split("", seen); n = 0; print; next }
                    key = "l" substr($0, i + 1) }
      key in seen { next }
      n < cap + 0 && length(key) <= 1024 { seen[key] = 1; n++ }
      { print }'
    printf '%s:dedupe 1 %s\n' "$((WT_SCAN_RC_KEY + 5))" "$?"
  } | {
        LC_ALL=C
        # Not `fail`: ShellCheck -x then reads every suite's `r1=fail-open`
        # that sources this file as arithmetic (SC2100).
        local line k rest key tag="" tn="" said="" n=0 krc unweighed=""
        local -A seen=() got=()
        while IFS= read -r line || [ -n "$line" ]; do
          k="${line%%:*}"; rest="${line#*:}"
          if [ "${#k}" -eq 19 ]; then
            # A reader's status: `NAME RC…`, once each.
            got[${rest%% *}]="${rest#* }"; continue
          fi
          if [ "${k%.5}" != "$k" ]; then
            # A match on line ${k%.5}; none on a tag's own line counts.
            [ "${k%.5}" != "$tn" ] || continue
            key="m$rest"
          elif [ "${rest:0:1}" != $'\t' ]; then
            tag="$rest"; tn="$k"; seen=(); n=0; continue
          else
            key="l$rest"
          fi
          # Once per tag and block; the same match, or keyed line, twice is
          # weighed once (at most 4096 remembered a block).
          [ "$tag" != "$said" ] || continue
          [ -z "${seen[$key]:-}" ] || continue
          if [ "${key:0:1}" = m ]; then
            if _wt_token_fake "$rest"; then krc=1; else krc=0; fi
          else
            _wt_line_keyed_secret "${rest:1}"; krc=$?
          fi
          case "$krc" in
            0) printf 'T%s\n' "$tag"; said="$tag"; continue ;;
            1) ;;
            *) unweighed="${unweighed:+$unweighed; }a keyed line could not be weighed" ;;
          esac
          [ "$n" -ge 4096 ] || { seen[$key]=1; n=$((n + 1)); }
        done
        _wt_read_ok "the secrets gate's tag grep" "${got[tags]:-}" || unweighed="${unweighed:+$unweighed; }tags"
        _wt_read_ok "the secrets gate's token grep, sed" "${got[matches]:-}" || unweighed="${unweighed:+$unweighed; }matches"
        _wt_read_ok "the secrets gate's kind-key grep, sed" "${got[kinds]:-}" || unweighed="${unweighed:+$unweighed; }kinds"
        _wt_read_ok "the secrets gate's keyed grep" "${got[keyed]:-}" || unweighed="${unweighed:+$unweighed; }keyed"
        # The merge has no grep: its `1` stands for one.
        _wt_read_ok "the secrets gate's merge (sort)" "${got[merge]:-}" || unweighed="${unweighed:+$unweighed; }merge"
        _wt_read_ok "the secrets gate's repeat filter (awk)" "${got[dedupe]:-}" || unweighed="${unweighed:+$unweighed; }dedupe"
        if [ -n "$unweighed" ]; then printf 'F%s\n' "$unweighed"; else printf 'K\n'; fi
      } | LC_ALL=C sort -u | LC_ALL=C awk '
        /^T/ { print substr($0, 2); next }
        /^K$/ { ok = 1; next }
        { bad = 1 }
        END { exit (ok && !bad) ? 0 : 3 }'
}

# _wt_scan_end — a line to end a scan's scratch with, new each call: the
# scratch is read as whole only when its last line is this one. A writer
# past the scratch's cap (`ulimit -f`, on the host) that swallows its
# EFBIG, as busybox awk does, leaves a file cut short and a clean exit; the
# end line, written after it, is then missing, and the scan is `unscanned`
# whatever the writer said (#1024 PR 2 r5, L1). It never starts with a tab
# (no content line is ever it), and no tag can be it but by a guess of 128
# random bits.
_wt_scan_end() {
  printf 'crew-scan-end %s\n' "$(od -An -N16 -tx1 /dev/urandom 2>/dev/null | tr -d ' \n')"
}

# _wt_scan_whole FILE END — 0 when FILE ends with the line END, written
# (`printf '\n%s\n'`) after the scratch's last write: every write before it
# landed whole. The newline before it ends a last line that had none.
_wt_scan_whole() {
  [ "${#2}" -gt 40 ] || return 1
  printf '\n%s\n' "$2" | cmp -s -- - <(tail -c "$((${#2} + 2))" -- "$1" 2>/dev/null)
}

# _wt_secret_hits PATH SPEC… — what a push from PATH would publish, read for
# secrets. A SPEC is `A..B` (the diff between two trees or commits),
# `log:SHA` (every commit of SHA no remote ref has, merges against their first
# parent, so a stash's index and untracked commits are read too), or
# `revs:FILE` (the commits FILE's revisions name, one per line as
# `git rev-list --stdin` reads them: the push gate's `SHA` and `^SHA` lines,
# #1006). Prints one line per hit, naming the path and never the content;
# prints "unscanned …" and counts as a hit when git could not answer.
# rc 0 hits (said) · 1 clean. Only rc 1 is clean (#1070 r3, C1): a caller
# refuses on any other status, a scan killed or run out of memory included.
_wt_secret_hits() {
  local path="$1" spec hits="" names f line m tagged revin end scanned; shift
  # The box's own attributes and textconv never decide what is read.
  local -a g=("${WT_SCAN_GIT[@]}" -C "$path")
  for spec in "$@"; do
    local -a range=() msgs=()
    revin=/dev/null
    case "$spec" in
      log:*) range=(log --no-renames --diff-merges=first-parent --format= "${spec#log:}" --not --remotes)
        msgs=(rev-list "${spec#log:}" --not --remotes) ;;
      revs:*) revin="${spec#revs:}"
        [ -r "$revin" ] || { hits="${hits}unscanned: no revision list"$'\n'; continue; }
        range=(log --no-renames --diff-merges=first-parent --format= --stdin)
        msgs=(rev-list --stdin) ;;
      *..*) range=(diff-tree -r --no-renames "${spec%%..*}" "${spec#*..}") ;;
      *) continue ;;
    esac
    if ! names="$("${g[@]}" "${range[@]}" --diff-filter=A --name-only 2>/dev/null <"$revin")"; then
      hits="${hits}unscanned: git could not list what $spec adds"$'\n'; continue
    fi
    while IFS= read -r f; do
      [ -n "$f" ] || continue
      ! _wt_secret_path "$f" || hits="${hits}secret-shaped path: $f"$'\n'
    done <<<"$names"
    # Every added line, under its file's name (once a file, never once a
    # line: #1024 PR 2 r4, H1), less the lines too short to hold a token
    # (WT_SCAN_MIN_LINE). A `+++ ` line is a file header only inside a
    # file's header block (from `diff --git` to its first `@@`), so an added
    # line that itself starts with "++ " is still read. The name is what
    # precedes a tab (git ends a name holding a space with one).
    tagged="$(mktemp "${TMPDIR:-/tmp}/wt-secret.XXXXXX")" || { hits="${hits}unscanned: no scratch file"$'\n'; continue; }
    if ! (set -o pipefail; "${g[@]}" "${range[@]}" -p --text --no-textconv --no-color --no-ext-diff 2>/dev/null <"$revin" \
      | LC_ALL=C awk -v min="$WT_SCAN_MIN_LINE" '/^diff --git /{ h = 1; f = ""; shown = 0; next }
             h && /^\+\+\+ /{ f = substr($0, 5); sub(/^b\//, "", f); sub(/\t.*/, "", f); next }
             h && /^@@/{ h = 0; next }
             h { next }
             /^\+/ && length($0) > min { if (!shown) { print f; shown = 1 }; print "\t" substr($0, 2) }' >"$tagged"); then
      rm -f "$tagged"; hits="${hits}unscanned: git could not read what $spec adds"$'\n'; continue
    fi
    end="$(_wt_scan_end)"
    printf '\n%s\n' "$end" >>"$tagged"
    _wt_scan_whole "$tagged" "$end" || hits="${hits}unscanned: the scan's scratch was cut short (what $spec adds)"$'\n'
    # The scan fails closed (#1070 r2, C1): what it found is said either way.
    scanned="$(_wt_scan_tagged "$tagged")" \
      || hits="${hits}unscanned: the secrets gate could not finish reading what $spec adds (its stderr says why)"$'\n'
    while IFS= read -r f; do
      [ -n "$f" ] && hits="${hits}token-shaped content in: $f"$'\n'
    done <<<"$scanned"
    # A commit's message is published with it: read it too (#993 r4), as git
    # stores it — every header and ident with it, in no output encoding
    # (#1006 r5).
    if [ "${#msgs[@]}" -gt 0 ]; then
      if ! "${g[@]}" "${msgs[@]}" 2>/dev/null <"$revin" | _wt_tag_commits "${g[@]}" >"$tagged"; then
        hits="${hits}unscanned: git could not read every commit $spec publishes"$'\n'
      fi
      end="$(_wt_scan_end)"
      printf '\n%s\n' "$end" >>"$tagged"
      _wt_scan_whole "$tagged" "$end" || hits="${hits}unscanned: the scan's scratch was cut short (the commits $spec publishes)"$'\n'
      scanned="$(_wt_scan_tagged "$tagged")" \
        || hits="${hits}unscanned: the secrets gate could not finish reading the commits $spec publishes (its stderr says why)"$'\n'
      while IFS= read -r f; do
        [ -n "$f" ] && hits="${hits}token-shaped content in: $f"$'\n'
      done <<<"$scanned"
    fi
    rm -f "$tagged"
  done
  [ -n "$hits" ] || return 1
  # The last stage fails closed too (#1070 r3, C1): a sort that could not
  # start or died took the hits with it, so the push is said unscanned.
  printf '%s' "$hits" | LC_ALL=C sort -u \
    || echo "unscanned: the secrets gate could not finish (sorting what it found failed)"
  return 0
}

# --- the push gate (#1006) ----------------------------------------------------
#
# The gate above guarded only the engine's own wip/ pushes. A builder's
# session pushes its PR branch itself, to the bot's fork — often PUBLIC — and
# that push went out unread. So every git a session runs carries crew's hooks
# (run_session's GIT_CONFIG_* core.hooksPath, shared/bin/push-gate.sh), and
# the pre-push hook asks this function about the push before git sends it.
#
# WHAT IT READS is everything the push would publish: every commit of every
# ref pushed that the TARGET does not already hold — not only the tip, so a
# token committed and then deleted in a later commit is still found — with
# the same content half and placeholder rules as above, and beside them what
# a push carries that is not a diff: the ref names, every commit's author and
# committer and message, every name a commit touches, and each annotated
# tag's whole object, down a chain of tags. A Git LFS pointer is blocked too:
# git-lfs uploads its content on its own, out of this gate's sight.
#
# CONTENT DECIDES, NOT NAMES (#1006 r2). A token in content is a secret. A
# secret-SHAPED PATH alone is not: `.npmrc`, `scripts/credentials-check.sh`
# and PEM certificates are everyday files in a repository. Its content is
# read like any other; holding no token it passes, except the names that are
# nothing but a secret by convention (_wt_high_risk_name: every .env* but a
# template, .netrc, .pgpass, a private key or a keystore, …), which are
# BLOCKED — asked about, not taken for a secret: their secret often has no
# token shape (a database password, a DER key). Names are read as git
# stores them (-z), never as it quotes them for a terminal. A ref or file name is weighed by
# _wt_name_secret: the `sk-` shape there needs a real key's length and mix,
# so `fix/sk-learn-compatibility-pin` is a branch, not a key.
#
# WHAT IT TRUSTS as already published is only what a remote holds, fetched
# fresh before every read into the gate's own ref namespace
# (refs/crew-push-gate/cache/: `t-<key>` per target URL, `up` for the
# upstream; --prune, so it mirrors the remote exactly after every fetch, and
# it keeps the objects referenced so the next push fetches only what is new):
# the push target's own branches and tags (git hands the hook its URL), and
# the upstream the engine recorded (`crew.fork-upstream`), fetched from
# https://github.com/<owner>/<name> — owner and name start alphanumeric, so
# `../evil` is never asked. (A `url.<base>.insteadOf` in the session's own
# git config can still point that URL elsewhere: same-user config, out of the
# gate's reach, like --no-verify.) Everything reachable from those tips is
# subtracted, so upstream history a clone never had is never read as the
# builder's. Local refs/remotes/* are never trusted: a session can write one
# onto any commit. When what a remote holds cannot be established — a fetch
# fails, or the commits to read reach a shallow clone's boundary — the push is
# refused as UNKNOWN, never as a secret.
#
# _wt_push_gate_hits PATH URL — stdin is the pre-push hook's own lines
# (`<local ref> <local sha> <remote ref> <remote sha>`). Prints one line per
# hit, never the secret: a secret hit (`token-shaped …`), or `blocked: …` (a
# high-risk file with no token in it), `unknown: …` (what the remote holds
# could not be established) or `lfs: …`. rc 0 hits (said) · 1 clean, or
# nothing pushed · 2 the gate could not finish (an `unscanned: …` line
# says so; #1070 r3, C1). Only rc 1 is clean: a caller refuses on any
# other status, a gate killed or run out of memory included.
_wt_shown_url() { sed -E 's#^([A-Za-z][A-Za-z0-9+.-]*://)[^/@]*@#\1#' <<<"$1"; }

# _wt_name_value_mixed VALUE — 0 when VALUE has 8 or more characters, with
# a digit, an upper- and a lower-case letter. Its own shopt: the caller may
# have nocasematch on.
_wt_name_value_mixed() {
  local v="$1" r=1 had_nocase=0
  shopt -q nocasematch && had_nocase=1
  shopt -u nocasematch
  if [ "${#v}" -ge 8 ] && [[ "$v" =~ [0-9] ]] && [[ "$v" =~ [A-Z] ]] && [[ "$v" =~ [a-z] ]]; then r=0; fi
  [ "$had_nocase" -eq 0 ] || shopt -s nocasematch
  return "$r"
}

# _wt_name_value_real VALUE — 0 when a keyed value in a NAME looks like a
# secret, not words. The value is judged a `/`-separated segment at a time
# (#1006 r7: `reset/flow/for/users/v2` is a path of words), and a segment
# counts when it is mixed (_wt_name_value_mixed), or holds anywhere in it a
# machine shape a real secret takes in one case only (#1006 r6): a run of 32
# or more hex or base64 characters with a digit in it (a 40-character AWS
# secret), or a UUID (an npm token) — so `<uuid>.json` and `<key>-wip` are
# still secrets. `reset-flow`, `redacted` are words.
_wt_name_value_real() {
  local rest="$1" seg r m
  while :; do
    seg="${rest%%/*}"
    _wt_name_value_mixed "$seg" && return 0
    r="$seg"
    while [[ "$r" =~ [A-Za-z0-9+]{32,} ]]; do
      m="${BASH_REMATCH[0]}"
      [[ "$m" =~ [0-9] ]] && return 0
      r="${r#*"$m"}"
    done
    [[ "$seg" =~ [0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12} ]] && return 0
    [ "${rest#*/}" != "$rest" ] || break
    rest="${rest#*/}"
  done
  return 1
}

# _wt_name_secret NAME — 0 when a ref or file NAME holds a token. As
# _wt_line_secret, except where a name reads like words: the `sk-` shape
# needs a 32-character body, and a keyed shape (`x/_password=…`) a value,
# that _wt_name_value_real takes for a secret. rc 2 when its grep failed
# (said on stderr; #1070 r2, C1): a caller treats it as unscanned, and one
# that shows a name redacts it.
_wt_name_secret() {
  local m body rc=""
  while IFS= read -r m; do
    case "$m" in $'\001rc '*) rc="${m#$'\001rc '}"; continue ;; esac
    [ -n "$m" ] || continue
    if [[ "$m" =~ ^($WT_SK_ESC|[^A-Za-z0-9_-])?sk-([A-Za-z0-9_-]+)$ ]]; then
      body="${BASH_REMATCH[${#BASH_REMATCH[@]}-1]}"
      if [ "${#body}" -lt 32 ] || ! _wt_name_value_mixed "$body"; then continue; fi
    fi
    _wt_token_fake "$m" || return 0
  done < <(LC_ALL=C grep -oaE -- "$WT_TOKEN_RE" <<<"$1"; printf '\001rc %s\n' "$?")
  _wt_read_ok "the secrets gate's name grep" "$rc" || return 2
  _wt_line_keyed_secret "$1" name
}

# _wt_high_risk_name PATH — 0 for the names that are a secret by convention:
# every .env* but a template (as _wt_secret_path exempts them), as the file
# or any directory on its path (`.env.d/app.conf`, `.env/prod`, #1006 r4),
# the files tools keep a password in, and private keys and keystores
# (#1006 r3).
_wt_high_risk_name() {
  local p="${1,,}" b rest c
  b="${p##*/}"
  case "/$p" in */.kube/config) return 0 ;; esac
  rest="$p"
  while :; do
    c="${rest%%/*}"
    case "$c" in .env.example|.env.sample|.env.template) ;; .env*) return 0 ;; esac
    [ "${rest#*/}" != "$rest" ] || break
    rest="${rest#*/}"
  done
  case "$b" in
    .netrc|.pgpass|.pypirc|.git-credentials|credentials.json) return 0 ;;
    id_rsa|id_dsa|id_ecdsa|id_ed25519|*.key|*.p8|*.ppk|*.p12|*.pfx|*.jks|*.keystore|*.kdbx) return 0 ;;
  esac
  return 1
}

# _wt_gate_allow_globs — PUSH_GATE_ALLOW_NAMES' globs, one per line, blank
# space trimmed. rc 1 (and nothing printed) when one of them matches every
# path: such a list is ignored whole, not trusted.
_wt_gate_allow_globs() {
  local gl out=""
  local -a globs=()
  IFS=, read -ra globs <<<"${PUSH_GATE_ALLOW_NAMES:-}"
  for gl in ${globs[@]+"${globs[@]}"}; do
    gl="${gl#"${gl%%[![:space:]]*}"}"; gl="${gl%"${gl##*[![:space:]]}"}"
    [ -n "$gl" ] || continue
    # A glob that matches a path made up on the spot is a match-everything
    # glob, however it is spelled (`*`, `?*`, `[!x]*`, `+(*)`, `**/.*`, …;
    # #1006 r6, r7): a plain name, a dot name, a dot name in a directory.
    # shellcheck disable=SC2053 # the glob is the point
    if [[ "crew-probe-$RANDOM/x.y" == ${gl,,} || ".crew-probe-$RANDOM" == ${gl,,} || "crew-probe-$RANDOM/.x" == ${gl,,} ]]; then return 1; fi
    out="${out}${gl}"$'\n'
  done
  printf '%s' "$out"
}

# _wt_gate_allowed PATH — 0 when the operator's PUSH_GATE_ALLOW_NAMES (a
# fleet.conf key, comma-separated globs over the repo-relative path; `*`
# crosses `/`; case ignored, as _wt_high_risk_name ignores it) names PATH.
# It lifts the high-risk NAME block only: PATH's content is read for tokens
# like any other. The hook sets the list from the box's conf, not from a
# variable the session sets.
_wt_gate_allowed() {
  local gl list
  list="$(_wt_gate_allow_globs)" || return 1
  while IFS= read -r gl; do
    [ -n "$gl" ] || continue
    # shellcheck disable=SC2053 # the glob is the point
    [[ "${1,,}" == ${gl,,} ]] && return 0
  done <<<"$list"
  return 1
}

# _wt_shown_path PATH — PATH on one line: a newline or tab in a name is
# written as \n or \t, so a hit stays one line.
_wt_shown_path() { local p="${1//$'\n'/\\n}"; printf '%s' "${p//$'\t'/\\t}"; }

# _wt_gate_fetch PATH URL NS — mirror URL's branches and tags into NS, in at
# most WT_GATE_FETCH_TIMEOUT seconds (300).
#
# A timeout must take the fetch's whole process group with it: git hands the
# transfer to a helper (git-remote-https, ssh), and with `timeout
# --foreground` only git itself is signalled — the helper lives on, holding
# the connection (#1006 r3). Without --foreground, timeout makes itself the
# leader of a process group of its own (its pid is the group's id) and
# signals the group; but it exits as soon as git does, so a helper that
# ignores TERM outlives it, and timeout's own --kill-after never fires. So
# once timeout returns, whatever is left in its group is sent TERM, given a
# second, then KILL (#1006 r4). The trade-off: a group of its own is not the
# terminal's, so a person's Ctrl-C at a terminal reaches git and the hook,
# not the fetch. So the group is used whenever stderr is not a terminal — a
# session, the engine — and --foreground only for a person at one, who can
# Ctrl-C (and whose fetch is then git's alone to end).
_wt_gate_fetch() {
  local secs="${WT_GATE_FETCH_TIMEOUT:-300}" pid rc
  [[ "$secs" =~ ^[1-9][0-9]{0,4}$ ]] || secs=300
  local -a fetch=(git -C "$1" -c gc.auto=0 -c maintenance.auto=false
    fetch -q --prune --no-tags --no-write-fetch-head --no-recurse-submodules
    "$2" "+refs/heads/*:$3/heads/*" "+refs/tags/*:$3/tags/*")
  if [ -t 2 ]; then
    GIT_TERMINAL_PROMPT=0 timeout --foreground --kill-after=10 "$secs" "${fetch[@]}" </dev/null >/dev/null 2>&1
    return
  fi
  GIT_TERMINAL_PROMPT=0 timeout "$secs" "${fetch[@]}" </dev/null >/dev/null 2>&1 &
  pid=$!
  wait "$pid"; rc=$?
  if kill -0 -- "-$pid" 2>/dev/null; then
    kill -TERM -- "-$pid" 2>/dev/null
    sleep 1
    kill -KILL -- "-$pid" 2>/dev/null
  fi
  return "$rc"
}

# _wt_gate_sweep PATH — the gate's refs outside its cache (a run before #1006
# r2 kept per-run refs; one killed mid-run left them) go.
_wt_gate_sweep() {
  git -C "$1" for-each-ref --format='delete %(refname)' refs/crew-push-gate/ 2>/dev/null \
    | grep -v '^delete refs/crew-push-gate/cache/' | git -C "$1" update-ref --stdin 2>/dev/null
  return 0
}

_wt_push_gate_hits() {
  local path="$1" url="$2" lref lsha rref up sha typ revs raw hits="" tagged f p ns_t ns_u="" shown shallow obj graft enc n end scanned nrc
  local -a pushed=() refnames=() nonc=()
  local -a g=("${WT_SCAN_GIT[@]}" -C "$path" -c gc.auto=0 -c maintenance.auto=false)
  shown="$(_wt_shown_url "$url")"
  while read -r lref lsha rref _; do
    [ -n "${lsha:-}" ] || continue
    [[ "$lsha" =~ ^0+$ ]] && continue # a delete publishes nothing
    pushed+=("$lsha"); refnames+=("$lref" "$rref")
  done
  [ "${#pushed[@]}" -gt 0 ] || return 1
  _wt_gate_sweep "$path"
  ns_t="refs/crew-push-gate/cache/t-$(printf '%s' "$url" | cksum | cut -d' ' -f1)"
  revs="$(mktemp "${TMPDIR:-/tmp}/wt-push-gate.XXXXXX")" || { echo "unknown: no scratch file"; return 0; }
  tagged="$(mktemp "${TMPDIR:-/tmp}/wt-push-gate.XXXXXX")" || { rm -f "$revs"; echo "unknown: no scratch file"; return 0; }
  # What the target holds, and what the upstream holds.
  _wt_gate_fetch "$path" "$url" "$ns_t" \
    || hits="unknown: could not establish what $shown already holds (its fetch failed)"
  up="$("${g[@]}" config --get crew.fork-upstream 2>/dev/null || true)"
  if [ -z "$hits" ] && [[ "$up" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*$ ]]; then
    ns_u="refs/crew-push-gate/cache/up"
    _wt_gate_fetch "$path" "https://github.com/$up.git" "$ns_u" \
      || hits="unknown: could not establish what upstream $up already has (its fetch failed)"
  fi
  if [ -z "$hits" ]; then
    # Each pushed object, peeled: one that ends at a commit is read as
    # history; one that ends at a blob or a tree (a tag can name either) is
    # read as objects, below.
    : >"$revs"
    for sha in "${pushed[@]}"; do
      typ="$("${g[@]}" cat-file -t "$sha^{}" 2>/dev/null)" || typ="" # Decision-path empty fallback: an unreadable object is walked as history, whose read then fails and blocks the push as unknown.
      case "$typ" in
        commit|"") printf '%s\n' "$sha" >>"$revs" ;;
        *) nonc+=("$("${g[@]}" rev-parse --verify -q "$sha^{}" 2>/dev/null)") ;;
      esac
    done
    "${g[@]}" for-each-ref --format='^%(objectname)' "$ns_t/" ${ns_u:+"$ns_u/"} >>"$revs" 2>/dev/null
    # A shallow clone's boundary hides its parents: what lies below it is unknown.
    shallow="$("${g[@]}" rev-parse --git-path shallow 2>/dev/null)"
    if [ -s "$shallow" ] && [ "$("${g[@]}" rev-list --stdin <"$revs" 2>/dev/null | grep -cFxf "$shallow")" -gt 0 ]; then
      hits="unknown: could not establish what $shown already has below this shallow clone's boundary (git fetch --unshallow, then push again)"
    fi
    # A grafts file rewrites history as git walks it, for the push and for
    # this read alike: what it hides cannot be told apart (#1006 r5).
    graft="${GIT_GRAFT_FILE:-$("${g[@]}" rev-parse --git-path info/grafts 2>/dev/null)}"
    case "$graft" in /*|"") ;; *) graft="$path/$graft" ;; esac
    if [ -z "$hits" ] && [ -s "$graft" ]; then
      hits="unknown: this repository has a grafts file, which changes what history a push walks (git replace --convert-graft-file, or remove it; then push again)"
    fi
  fi
  if [ -z "$hits" ]; then
    raw="$(_wt_secret_hits "$path" "revs:$revs")"; nrc=$?
    # Only its "clean" (rc 1) is clean (#1070 r3, C1): a scan that died, or
    # said nothing with a hit's rc, has not read the push.
    if [ "$nrc" -ne 1 ] && { [ "$nrc" -ne 0 ] || [ -z "$raw" ]; }; then
      hits="${hits:+$hits$'\n'}unscanned: the secrets gate did not finish reading what this push adds (rc $nrc)"
    fi
    # A secret-shaped path is weighed by its content (read just above), not
    # by its name: _wt_secret_hits' own path lines are dropped.
    while IFS= read -r f; do
      case "$f" in
        ""|"secret-shaped path: "*) ;;
        *) hits="${hits:+$hits$'\n'}$f" ;;
      esac
    done <<<"$raw"
    # Every name the pushed commits add, as git stores it (-z: no quoting):
    # one that is a secret by convention, with no token found in it, is
    # asked about. git's status comes last, after a line no name can be
    # (#1070 r3: a log that failed blocked nothing).
    end="$(_wt_scan_end)"; nrc=""
    while IFS= read -r -d '' p; do
      case "$p" in "$end "*) nrc="${p#"$end "}"; continue ;; esac
      if [ -z "$p" ] || ! _wt_high_risk_name "$p" || _wt_gate_allowed "$p"; then continue; fi
      grep -qxF -- "token-shaped content in: $p" <<<"$raw" && continue
      hits="${hits:+$hits$'\n'}blocked: a file that is a secret by its name, with no token in it: $(_wt_shown_path "$p")"
    done < <("${g[@]}" log --stdin --no-renames --diff-merges=combined --diff-filter=A --format= --name-only -z <"$revs" 2>/dev/null
      printf '%s %s\0' "$end" "$?")
    # `0` stands for the grep this read has none of.
    _wt_read_ok "the secrets gate's added-name read (git log)" "0 ${nrc:-none}" \
      || hits="${hits:+$hits$'\n'}unscanned: the secrets gate could not read every name this push adds (its stderr says why)"
    # The names a push publishes: its refs, every name a commit touches.
    for f in "${refnames[@]}"; do
      _wt_name_secret "$f"
      case $? in
        0) hits="${hits:+$hits$'\n'}token-shaped ref name"; break ;;
        2) hits="${hits:+$hits$'\n'}unscanned: the secrets gate could not weigh a ref name (its stderr says why)"; break ;;
      esac
    done
    # Only a name one of the shapes can match, read case-insensitively (a
    # superset), is weighed one by one (#1070 r2, C3: a grep a name, 30,000
    # names): one grep for them all, whose status, and git's, come last,
    # after a line no name can be (`end`, 128 random bits). Either failing
    # is unscanned.
    end="$(_wt_scan_end)"; nrc=""
    while IFS= read -r -d '' f; do
      case "$f" in "$end "*) nrc="${f#"$end "}"; continue ;; esac
      [ -n "$f" ] || continue
      _wt_name_secret "$f"
      case $? in
        0) hits="${hits:+$hits$'\n'}token-shaped file name"; nrc="0 0"; break ;;
        2) hits="${hits:+$hits$'\n'}unscanned: the secrets gate could not weigh a file name (its stderr says why)"; nrc="0 0"; break ;;
      esac
    done < <("${g[@]}" log --stdin --no-renames --diff-merges=combined --format= --name-only -z <"$revs" 2>/dev/null \
      | LC_ALL=C grep -zaiE -e "$WT_TOKEN_RE" -e "$WT_TOKEN_RE_I"
      printf '%s %s %s\0' "$end" "${PIPESTATUS[1]}" "${PIPESTATUS[0]}")
    # grep's status, then git's.
    _wt_read_ok "the secrets gate's file-name read (git log, grep)" "$nrc" \
      || hits="${hits:+$hits$'\n'}unscanned: the secrets gate could not read every file name this push sends (its stderr says why)"
    # Who made every commit, and its message, are read as git stores them
    # (_wt_secret_hits, _wt_tag_commits). A commit that declares a message
    # encoding other than UTF-8 is blocked: its bytes are not what a reader
    # of it sees, and not what this gate can match a token in (#1006 r5).
    if ! "${g[@]}" rev-list --stdin <"$revs" 2>/dev/null | _wt_tag_commits "${g[@]}" >"$tagged"; then
      hits="${hits:+$hits$'\n'}unknown: git could not read every commit this push sends"
    fi
    end="$(_wt_scan_end)"
    printf '\n%s\n' "$end" >>"$tagged"
    _wt_scan_whole "$tagged" "$end" || hits="${hits:+$hits$'\n'}unscanned: the scan's scratch was cut short (every commit's encoding)"
    while IFS=$'\t' read -r sha enc; do
      case "${enc,,}" in
        ""|utf-8|utf8) ;;
        *) hits="${hits:+$hits$'\n'}encoding: commit $sha declares its message in ${enc//[^A-Za-z0-9_.:-]/?}, not UTF-8" ;;
      esac
    done < <(LC_ALL=C awk '!/^\t/ { tg = $0; next }
          tg ~ /^commit header / && /^\tencoding / {
          s = tg; sub(/^commit header /, "", s); e = substr($0, 11); sub(/\t.*/, "", e); print s "\t" e }' "$tagged")
    : >"$tagged"
    # A tag, annotated or not, may name a blob or a tree rather than a
    # commit. What it publishes is read by the same rules (#1006 r6): every
    # blob's content, every name in a new tree, less what the remotes hold.
    # rev-list cannot subtract a remote's commits from a blob or a tree (no
    # commit is walked), so every object the remotes' tips reach is listed
    # once and skipped (#1006 r7): a public blob is not re-read, and a public
    # blob under a high-risk name in a new tree is not asked about. It costs
    # one walk of the remotes' objects, paid only by a push of such a tag.
    if [ "${#nonc[@]}" -gt 0 ]; then
      local -A known=()
      while read -r obj _; do
        [ -n "$obj" ] && known["$obj"]=1
      done < <(sed -n 's/^\^//p' "$revs" | "${g[@]}" rev-list --objects --stdin 2>/dev/null)
      while read -r typ obj p; do
        [ -n "$obj" ] || continue
        [ -z "${known[$obj]:-}" ] || continue
        if [ "$typ" = blob ]; then
          # The label goes through the environment: awk -v would read a
          # backslash in a name as an escape.
          "${g[@]}" cat-file blob "$obj" 2>/dev/null \
            | WT_T="tagged object $(_wt_shown_path "${p:-${obj:0:12}}")" LC_ALL=C awk 'NR == 1 { print ENVIRON["WT_T"] } { print "\t" $0 }' >>"$tagged"
        fi
        [ "$typ" = tree ] || continue
        # A new tree publishes every name in it, whether or not the remote
        # already has the blob behind the name: read them from the tree.
        while IFS=$'\t' read -r -d '' f n; do
          n="${p:+$p/}$n"
          _wt_name_secret "$n"
          case $? in
            0) hits="${hits:+$hits$'\n'}token-shaped file name" ;;
            2) hits="${hits:+$hits$'\n'}unscanned: the secrets gate could not weigh a file name (its stderr says why)" ;;
          esac
          if [ "${f#* }" != "${f#* blob }" ] && [ -z "${known[${f##* }]:-}" ] \
            && _wt_high_risk_name "$n" && ! _wt_gate_allowed "$n"; then
            hits="${hits:+$hits$'\n'}blocked: a file that is a secret by its name, with no token in it: $(_wt_shown_path "$n")"
          fi
        done < <("${g[@]}" ls-tree -z "$obj" 2>/dev/null)
      done < <({ printf '%s\n' "${nonc[@]}"; grep '^\^' "$revs"; } \
        | "${g[@]}" rev-list --objects --stdin 2>/dev/null \
        | "${g[@]}" cat-file --batch-check='%(objecttype) %(objectname) %(rest)' 2>/dev/null)
    fi
    # Every annotated tag's whole object, down the chain.
    for sha in "${pushed[@]}"; do
      obj="$sha"
      while typ="$("${g[@]}" cat-file -t "$obj" 2>/dev/null)" && [ "$typ" = tag ]; do
        { printf 'tag %s\n' "${obj:0:12}"; "${g[@]}" cat-file tag "$obj" 2>/dev/null | sed 's/^/	/'; } >>"$tagged"
        obj="$("${g[@]}" cat-file tag "$obj" 2>/dev/null | sed -n '1s/^object //p')"
        [ -n "$obj" ] || break
      done
      [ -n "$typ" ] || hits="${hits:+$hits$'\n'}unknown: $sha is not in this repository"
    done
    end="$(_wt_scan_end)"
    printf '\n%s\n' "$end" >>"$tagged"
    _wt_scan_whole "$tagged" "$end" || hits="${hits:+$hits$'\n'}unscanned: the scan's scratch was cut short (tags and the objects they name)"
    scanned="$(_wt_scan_tagged "$tagged")" \
      || hits="${hits:+$hits$'\n'}unscanned: the secrets gate could not finish reading the tags and the objects they name (its stderr says why)"
    while IFS= read -r f; do
      [ -n "$f" ] && hits="${hits:+$hits$'\n'}token-shaped content in: $f"
    done <<<"$scanned"
    # Git LFS content goes up through git-lfs, which this gate cannot read.
    # A merge is read as a combined diff (#1006 r5): only a line new to
    # every parent counts (as many leading `+` as parents), so merging main
    # in does not re-flag the pointers main already has.
    while IFS= read -r f; do
      [ -n "$f" ] && hits="${hits:+$hits$'\n'}lfs: a Git LFS pointer in $f"
    done < <("${g[@]}" log --stdin --no-renames --diff-merges=combined --format= -p --text --no-textconv --no-color --no-ext-diff <"$revs" 2>/dev/null \
      | LC_ALL=C awk '/^diff --(git|cc|combined) /{ h = 1; n = 1; next }
             h && /^\+\+\+ /{ f = substr($0, 5); sub(/^b\//, "", f); next }
             h && /^@@/{ h = 0; match($0, /^@+/); n = RLENGTH - 1; if (n < 1) n = 1
                         p = ""; for (i = 0; i < n; i++) p = p "+"; next }
             h { next }
             substr($0, 1, n) == p && substr($0, n + 1) ~ /^version https:\/\/git-lfs\.github\.com\/spec\// { print f }' | sort -u)
  fi
  rm -f "$revs" "$tagged"
  [ -n "$hits" ] || return 1
  # A path in a hit can itself be the secret: such a line is said redacted.
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    # Shown only when its weigh said "no token" (1): a weigh that failed
    # (2) redacts too.
    _wt_name_secret "${f#*: }"
    case $? in
      1) printf '%s\n' "$f" ;;
      0) printf '%s\n' "${f%%:*}: (redacted: a token-shaped name)" ;;
      *) printf '%s\n' "${f%%:*}: (redacted: the gate could not weigh it)" ;;
    esac
  done <<<"$hits" | LC_ALL=C sort -u && return 0
  # The gate's last stage fails closed (#1070 r3, C1): a sort that could
  # not start or died took every hit with it. rc 2, said on stdout.
  echo "unscanned: the secrets gate could not finish (sorting what it found failed)"
  return 2
}
