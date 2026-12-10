#!/usr/bin/env bash
# crew-service-wake.sh — one wake of a judgment role run as a service (#994).
#
#   crew-service-wake.sh <role> <fleet> [--timeout S] [--model M] [--autonomy propose|ring1]
#
# Run AS THE ROLE'S OWN USER (shared/lib/services.sh: crew-svc-<role>-<fleet>),
# e.g. by root in the box: runuser -u crew-svc-mechanic-host -- crew-service-wake.sh mechanic host
#
# It is the same headless CLI call every member makes, with three things
# different (rulings D1, D2):
#
#   ONLY THE ROLE'S MCP SERVER. The agent profile's bot_cli_service_cmd builds
#   the call: no built-in tool (no shell, no file read or edit, no web), only
#   the role's own server, with nothing to approve by hand. A profile that has
#   no verified way to say that does not define the hook, and the wake is
#   refused (exit 3) rather than run with more tools than the role's.
#   NO CREDENTIAL BUT THE MODEL'S. The CLI starts from an empty environment:
#   HOME, PATH, LANG, TMPDIR, the agent's own login (read from <dir>/credential
#   into the variable the profile names, never onto a command line) and the
#   profile's BOT_CLI_SERVICE_ENV switches. GH_TOKEN,
#   the engine's App, the operator's environment: none of it crosses. The MCP
#   server is started under `env -i` and holds nothing at all. A role's home
#   holding a GitHub credential refuses the wake.
#   ITS OWN USER AND FOLDER. It refuses to run as root, as another user, or
#   on a folder that is not this user's and 0700.
#
# What the role decides lands in <dir>/outbox/new as bus messages its server
# wrote; the engine, which holds the tokens, acts on them. The wake writes
# <dir>/last-wake.out (the CLI's own output), last-wake.err, and
# last-wake.json: start, end, rc, how many messages the wake wrote, and the
# seconds from the start to the first one (the drill's time to first action).
#
# Exit: the CLI's rc; 2 usage; 3 the agent cannot run a role as a service;
# 1 any other refusal (nothing was run).
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SHARED="$(dirname "$HERE")"
# shellcheck source=shared/lib/services.sh
. "$SHARED/lib/services.sh"

die() { echo "crew-service-wake: $1" >&2; exit "${2:-1}"; }
usage() { die "usage: crew-service-wake.sh <role> <fleet> [--timeout S] [--model M] [--autonomy propose|ring1]" 2; }

[ "$#" -ge 2 ] || usage
ROLE="$1" FLEET="$2"; shift 2
TIMEOUT=900 MODEL="" AUTONOMY=propose
while [ "$#" -gt 0 ]; do
  case "$1" in
    --timeout) [[ "${2:-}" =~ ^[1-9][0-9]{0,4}$ ]] || usage; TIMEOUT="$2"; shift 2 ;;
    --model) [[ "${2:-}" =~ ^[A-Za-z0-9._:-]{1,64}$ ]] || usage; MODEL="$2"; shift 2 ;;
    --autonomy) case "${2:-}" in propose|ring1) AUTONOMY="$2" ;; *) usage ;; esac; shift 2 ;;
    *) usage ;;
  esac
done
USER_NAME="$(service_user "$ROLE" "$FLEET")" || exit 2
DIR="$(service_dir "$ROLE" "$FLEET")" || exit 2
read -r SERVER SERVER_SCRIPT <<<"$(service_server "$ROLE")"
[ -n "${SERVER_SCRIPT:-}" ] || die "$ROLE has no MCP server" 2

# --- who, and where -----------------------------------------------------------
[ "$(id -u)" -ne 0 ] || die "refusing to run the $ROLE as root: run it as $USER_NAME (runuser -u $USER_NAME -- $0 $ROLE $FLEET)"
[ "$(id -un)" = "$USER_NAME" ] || die "this is $USER_NAME's service, and this is $(id -un)"
[ -d "$DIR" ] || die "$DIR does not exist (service_provision $ROLE $FLEET, as root)"
[ -O "$DIR" ] || die "$DIR is not $USER_NAME's"
[ "$(stat -c %a "$DIR")" = 700 ] || die "$DIR is mode $(stat -c %a "$DIR"); a service's folder is 0700"
# One wake of a role at a time: a second one while the first runs is refused.
exec 9>"$DIR/.wake.lock" || die "cannot open $DIR/.wake.lock"
flock -n 9 || die "the $ROLE ($FLEET) is already awake"
for f in home/.config/gh/hosts.yml home/.git-credentials home/.netrc; do
  [ ! -e "$DIR/$f" ] || die "$DIR/$f is a GitHub credential in the $ROLE's reach; the engine holds those (remove it)"
done

# --- the agent, and its restricted call ----------------------------------------
AGENT="$(tr -d '[:space:]' <"$DIR/agent" 2>/dev/null)"
if ! [[ "$AGENT" =~ ^[a-z]{1,16}$ ]] || [ ! -f "$SHARED/conf/agents/$AGENT.conf" ]; then
  die "$DIR/agent names no agent profile ('$AGENT')"
fi
export HOME="$DIR/home"
# shellcheck disable=SC1090
. "$SHARED/conf/agents/$AGENT.conf"
declare -F bot_cli_service_cmd >/dev/null \
  || die "the $AGENT profile has no verified way to run with only an MCP server's tools; the $ROLE cannot run as a service on it" 3
CRED_ENV=""
for kind in ${AGENT_CRED_KINDS:-}; do
  IFS=: read -r _ how name <<<"$kind"
  if [ "$how" = env ] && [[ "$name" =~ ^[A-Z][A-Z0-9_]*$ ]]; then CRED_ENV="$name"; break; fi
done
[ -n "$CRED_ENV" ] || die "the $AGENT profile names no login that travels in the environment" 3
[ -s "$DIR/credential" ] || die "$DIR/credential is empty: the engine stages the $AGENT login there"

# --- what the engine staged, as the prompt ---------------------------------------
case "$ROLE" in
  mechanic)
    STAGED="$DIR/diagnoses.json"
    jq -e '(.home | type == "string") and (.diagnoses | type == "array" and length > 0)' "$STAGED" >/dev/null 2>&1 \
      || die "$STAGED holds no diagnosis; nothing to wake for"
    HOME_REPO="$(jq -r .home "$STAGED")"
    BLOCK="$(jq -r '.diagnoses[] | "--- #\(.number) \(.title // "")\n\(.body // "")\n"' "$STAGED")"
    # shellcheck source=shared/lib/duty-chairs.sh
    . "$SHARED/lib/duty-chairs.sh"
    RULES="$(MECHANIC_AUTONOMY="$AUTONOMY" _mechanic_rules)"
    PROMPT="$(cat "$SHARED/prompts/mechanic-service.txt")"
    PROMPT="${PROMPT//"{{HOME}}"/"$HOME_REPO"}"
    PROMPT="${PROMPT//"{{AUTONOMY_RULES}}"/"$RULES"}"
    PROMPT="${PROMPT//"{{DIAGNOSES}}"/"$BLOCK"}"
    ;;
esac

# The server starts under env -i: whatever the CLI's environment holds, the
# server holds nothing (it also drops its own environment on start).
jq -n --arg name "$SERVER" --arg py "$(command -v python3 || echo /usr/bin/python3)" \
  --arg script "$SHARED/bin/$SERVER_SCRIPT" --arg dir "$DIR" \
  '{mcpServers: {($name): {type: "stdio", command: "/usr/bin/env",
     args: ["-i", "PATH=/usr/bin:/bin", "LANG=C.UTF-8", $py, $script, "--dir", $dir]}}}' \
  >"$DIR/mcp.json" || die "could not write $DIR/mcp.json"
bot_cli_service_cmd "$DIR/mcp.json" "$SERVER" "$MODEL" \
  || die "the $AGENT profile declined to build a restricted call" 3

# --- the wake ----------------------------------------------------------------------
START="$(date +%s.%N)"
(
  path="${BOT_PATH_PREPEND:+$BOT_PATH_PREPEND:}/usr/local/bin:/usr/bin:/bin"
  cred="$(cat "$DIR/credential")"
  while read -r v; do unset "$v" 2>/dev/null; done < <(compgen -e)
  export HOME="$DIR/home" PATH="$path" LANG=C.UTF-8 TMPDIR="$DIR/tmp"
  export "$CRED_ENV=$cred"
  unset cred
  for kv in ${BOT_CLI_SERVICE_ENV[@]+"${BOT_CLI_SERVICE_ENV[@]}"}; do
    [[ "$kv" =~ ^[A-Z][A-Z0-9_]*=[A-Za-z0-9._-]*$ ]] && export "${kv?}"
  done
  exec 9>&-
  cd "$DIR/work" || exit 1
  exec timeout -k 10 "$TIMEOUT" "${BOT_CLI_SERVICE_CMD[@]}" "$PROMPT"
) </dev/null >"$DIR/last-wake.out" 2>"$DIR/last-wake.err"
RC=$?
END="$(date +%s.%N)"
FIRST="$(find "$DIR/outbox/new" "$DIR/outbox/cur" -type f -newermt "@$START" -printf '%T@\n' 2>/dev/null | sort -n | head -1)"
COUNT="$(find "$DIR/outbox/new" "$DIR/outbox/cur" -type f -newermt "@$START" 2>/dev/null | wc -l | tr -d ' ')"
jq -n --arg role "$ROLE" --arg fleet "$FLEET" --arg agent "$AGENT" --argjson start "$START" --argjson end "$END" \
  --argjson rc "$RC" --argjson count "$COUNT" --arg first "$FIRST" \
  '{role: $role, fleet: $fleet, agent: $agent, start: $start, end: $end, rc: $rc, messages: $count,
    first_action_s: (if $first == "" then null else (($first | tonumber) - $start) end)}' \
  >"$DIR/last-wake.json" 2>/dev/null || true
echo "crew-service-wake: $ROLE ($FLEET) on $AGENT — rc $RC, $COUNT message(s) for the engine"
exit "$RC"
