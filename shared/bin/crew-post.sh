#!/usr/bin/env bash
# crew-post.sh — `crew post`: an agent's one way to ask the host (#984).
#
#   crew-post.sh <type> [--repo OWNER/REPO] [--ref REF] [--body TEXT | --body-file FILE|-]
#                       [--set KEY=VALUE]... [--json KEY=JSON]...
#
# Writes ONE JSON object to `$DUTY_DIR/outbox/tmp/<id>`, then renames it into
# `$DUTY_DIR/outbox/new/<id>`. The rename is the delivery: the host's
# collector (crew-outbox-watch.sh, run by the host over `box exec`) only ever
# reads new/, and a rename inside one filesystem is atomic, so it sees the
# whole message or none of it.
#
# The message carries `id`, `type`, `posted_at`, and whichever of `repo`,
# `ref`, `body`, `--set` (a string) and `--json` (any JSON value: `ask`'s
# options list, #1016) fields were given. It never carries who sent it:
# the host takes the sender from the box it read the message from, and
# ignores any sender-like field a message brings.
#
# Prints the message id on success. Exit 2 is a usage error, 1 a write that
# failed (nothing reached new/).
set -uo pipefail
DUTY_DIR="${DUTY_DIR:-$HOME/duty}"
# The bus's cap, fixed: the host (floor/bus.py MAX_BYTES) judges by the same
# number, so it is not a knob a box could set apart from it.
BUS_MAX_BYTES=65536
# One --json value's most bytes, checked before jq parses it.
JSON_MAX_BYTES=16384

usage() {
  echo "usage: crew-post.sh <type> [--repo OWNER/REPO] [--ref REF] [--body TEXT | --body-file FILE|-] [--set KEY=VALUE]... [--json KEY=JSON]..." >&2
  exit 2
}

type="${1:-}"
[ -n "$type" ] || usage
case "$type" in
  -*) usage ;;
  *[!a-z0-9-]*) echo "crew-post.sh: a type is lowercase letters, digits and '-' ('$type')" >&2; exit 2 ;;
esac
shift

command -v jq >/dev/null || { echo "crew-post.sh: jq is required" >&2; exit 1; }

msg="$(jq -n --arg type "$type" '{type: $type}')"
while [ $# -gt 0 ]; do
  case "$1" in
    --repo|--ref|--body)
      [ $# -ge 2 ] || usage
      msg="$(jq --arg k "${1#--}" --arg v "$2" '.[$k] = $v' <<<"$msg")"; shift 2 ;;
    --body-file)
      [ $# -ge 2 ] || usage
      if [ "$2" = - ]; then body="$(cat)"; else body="$(cat -- "$2")" || exit 1; fi
      msg="$(jq --arg v "$body" '.body = $v' <<<"$msg")"; shift 2 ;;
    --set|--json)
      [ $# -ge 2 ] || usage
      key="${2%%=*}"
      case "$2" in *=*) ;; *) echo "crew-post.sh: $1 wants KEY=VALUE ('$2')" >&2; exit 2 ;; esac
      case "$key" in
        ''|*[!a-z0-9_]*) echo "crew-post.sh: a field name is lowercase letters, digits and '_' ('$key')" >&2; exit 2 ;;
        id|type|posted_at) echo "crew-post.sh: '$key' is set by crew post itself" >&2; exit 2 ;;
      esac
      if [ "$1" = --set ]; then
        msg="$(jq --arg k "$key" --arg v "${2#*=}" '.[$k] = $v' <<<"$msg")"
      else
        val="${2#*=}"
        vbytes="$(printf '%s' "$val" | wc -c)"
        if [ "$vbytes" -gt "$JSON_MAX_BYTES" ]; then
          echo "crew-post.sh: --json $key is $vbytes bytes; at most $JSON_MAX_BYTES" >&2; exit 2
        fi
        # One JSON value, whole (jq reads a stream, so `1 2` is two), and no
        # number JSON cannot carry: jq reads `nan` and `Infinity`, the host
        # (Python's json) must never be handed one.
        if ! jq -e -n --arg v "$val" '[$v | fromjson] as $a | ($a | length) == 1
             and ([$a[] | .. | numbers | select(isnan or isinfinite or . > 1.7e308 or . < -1.7e308)] | length) == 0' \
             >/dev/null 2>&1; then
          echo "crew-post.sh: --json $key is not one JSON value ('$val')" >&2; exit 2
        fi
        msg="$(jq --arg k "$key" --arg v "$val" '.[$k] = ($v | fromjson)' <<<"$msg")" || exit 2
      fi
      shift 2 ;;
    *) usage ;;
  esac
done

# The id is the file's name: unique per box (time, pid, randomness), and the
# host's idempotency key together with the box it came from.
id="$(date -u '+%Y%m%dT%H%M%S').$(date -u '+%N' | cut -c1-6).$$.$(od -An -N4 -tx4 /dev/urandom | tr -d ' \n')"
msg="$(jq -c --arg id "$id" --arg at "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" '. + {id: $id, posted_at: $at}' <<<"$msg")"
bytes="$(printf '%s\n' "$msg" | wc -c)"
if [ "$bytes" -gt "$BUS_MAX_BYTES" ]; then
  echo "crew-post.sh: the message is $bytes bytes; the bus takes at most $BUS_MAX_BYTES" >&2; exit 2
fi

for d in tmp new cur; do mkdir -p "$DUTY_DIR/outbox/$d" || exit 1; done
tmp="$DUTY_DIR/outbox/tmp/$id"
printf '%s\n' "$msg" >"$tmp" || { rm -f "$tmp"; exit 1; }
sync -- "$tmp" 2>/dev/null || true
mv -- "$tmp" "$DUTY_DIR/outbox/new/$id" || { rm -f "$tmp"; exit 1; }
printf '%s\n' "$id"
