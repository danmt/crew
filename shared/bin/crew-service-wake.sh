#!/bin/bash
# crew-service-wake.sh — one wake of a judgment role run as a service (#994).
#
#   crew-service-wake.sh <role> <fleet> [--timeout S] [--model M] [--autonomy propose|ring1]
#
# Run AS THE ROLE'S OWN USER (shared/lib/services.sh: crew-svc-<role>-<fleet>),
# e.g. by root in the box: runuser -u crew-svc-mechanic-host -- crew-service-wake.sh mechanic host
#
# It is the same headless CLI call every member makes, with these things
# different (rulings D1, D2):
#
#   ONLY THE ROLE'S MCP SERVER. The agent profile's bot_cli_service_cmd builds
#   the call: no built-in tool (no shell, no file read or edit, no web), only
#   the role's own server, with nothing to approve by hand. A profile that has
#   no verified way to say that declines the hook, and the wake is refused
#   (exit 3) rather than run with more tools than the role's.
#   NO CREDENTIAL BUT THE MODEL'S, IN NO PROCESS OF THIS USER'S. The very first
#   thing the wake does is re-execute itself under `env -i` unless its
#   environment already holds nothing but the allow-list below, so not even
#   its own /proc/<pid>/environ keeps what its caller had (runuser without -l
#   passes root's environment through). The CLI is exec'd through `env -i`
#   too: HOME, PATH, LANG, TMPDIR, the profile's BOT_CLI_SERVICE_ENV switches,
#   and the agent's own login, read from <dir>/credential by a fixed `bash -c`
#   just before the exec, never on a command line. The MCP server starts under
#   `env -i` and re-executes itself empty.
#   NOTHING THE ROLE COULD HAVE CHANGED RUNS. PATH is /usr/local/bin:/usr/bin:/bin
#   and nothing else (never the profile's BOT_PATH_PREPEND, which is the role's
#   own home); the CLI, timeout, env, bash, python3 and every crew file the
#   wake reads must be root's and not writable by this user, nor their folders.
#   THE PROMPT ON STDIN, from a 0600 file: the staged text is in no process's
#   argv, where every user of the box could read it in /proc/<pid>/cmdline.
#   ITS OWN USER AND FOLDER. It refuses to run as root; the folder must be
#   root's with this user's group (0750) and its leaves this user's (0700),
#   with no symlink anywhere root or the wake writes.
#
# The environment it keeps (the allow-list): CREW_SERVICES_DIR (the services
# root), CREW_SERVICES_OWNER_UID (who must own it: root, 0, unless set) and
# CREW_SERVICE_CLI (an absolute path to the agent's CLI, which the same checks
# hold to). Anything else is dropped.
#
# What the role decides lands in <dir>/outbox/new as bus messages its server
# wrote; the engine, which holds the tokens, acts on them. The wake writes, in
# <dir>/run/: last-wake.out (the CLI's own output), last-wake.err, and
# last-wake.json: start, end, rc, how many messages the wake wrote, and the
# seconds from the start to the first one (the drill's time to first action).
#
# Exit: the CLI's rc; 2 usage; 3 the agent cannot run a role as a service;
# 1 any other refusal (nothing was run).
set -uo pipefail

# --- 0. a clean environment, before anything else --------------------------------
WAKE_PATH=/usr/local/bin:/usr/bin:/bin
_wake_env_clean() {
  local kv
  while IFS= read -r -d '' kv; do
    case "${kv%%=*}" in
      PWD|OLDPWD|SHLVL|_|CREW_SERVICES_DIR|CREW_SERVICES_OWNER_UID|CREW_SERVICE_CLI|CREW_SERVICE_WAKE_CLEAN) ;;
      PATH) [ "$kv" = "PATH=$WAKE_PATH" ] || return 1 ;;
      LANG) [ "$kv" = LANG=C.UTF-8 ] || return 1 ;;
      *) return 1 ;;
    esac
  done < <(/usr/bin/env -0)
}
if ! _wake_env_clean; then
  if [ -n "${CREW_SERVICE_WAKE_CLEAN:-}" ]; then
    echo "crew-service-wake: the environment is still not clean after env -i; refusing" >&2; exit 1
  fi
  _keep=()
  for _k in CREW_SERVICES_DIR CREW_SERVICES_OWNER_UID CREW_SERVICE_CLI; do
    [ -z "${!_k:-}" ] || _keep+=("$_k=${!_k}")
  done
  exec /usr/bin/env -i PATH="$WAKE_PATH" LANG=C.UTF-8 CREW_SERVICE_WAKE_CLEAN=1 ${_keep[@]+"${_keep[@]}"} \
    /bin/bash "$(/usr/bin/readlink -f -- "${BASH_SOURCE[0]}")" "$@"
fi
unset CREW_SERVICE_WAKE_CLEAN

SELF="$(readlink -f -- "${BASH_SOURCE[0]}")"
SHARED="$(dirname "$(dirname "$SELF")")"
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
OWNER_UID="${CREW_SERVICES_OWNER_UID:-0}"
[[ "$OWNER_UID" =~ ^[0-9]{1,10}$ ]] || die "CREW_SERVICES_OWNER_UID is not a uid" 2

# --- who, and where -----------------------------------------------------------
[ "$EUID" -ne 0 ] || die "refusing to run the $ROLE as root: run it as $USER_NAME (runuser -u $USER_NAME -- $SELF $ROLE $FLEET)"
MY_GID="$(id -g)"
# want PATH OWNER MODE [GROUP] — a real directory (no symlink) owned so, mode so.
want() {
  if [ -L "$1" ] || [ ! -d "$1" ]; then die "$1 is not a directory (or is a symlink)"; fi
  [ "$(stat -c %u "$1")" = "$2" ] || die "$1 is not owned by uid $2"
  [ "$(stat -c %a "$1")" = "$3" ] || die "$1 is mode $(stat -c %a "$1"), not $3"
  [ -z "${4:-}" ] || [ "$(stat -c %g "$1")" = "$4" ] || die "$1 is not group $4's"
}
[ -d "$DIR" ] || die "$DIR does not exist (service_provision $ROLE $FLEET, as root)"
want "$DIR" "$OWNER_UID" 750 "$MY_GID"
want "$DIR/outbox" "$OWNER_UID" 750 "$MY_GID"
for d in $SERVICE_ROLE_DIRS; do want "$DIR/$d" "$EUID" 700; done
for f in home/.config/gh/hosts.yml home/.git-credentials home/.netrc; do
  [ ! -e "$DIR/$f" ] || die "$DIR/$f is a GitHub credential in the $ROLE's reach; the engine holds those (remove it)"
done
# One wake of a role at a time: a second one while the first runs is refused.
exec 9>"$DIR/run/.wake.lock" || die "cannot open $DIR/run/.wake.lock"
flock -n 9 || die "the $ROLE ($FLEET) is already awake"

# safe FILE — root's (or the services owner's), and neither it nor its folder
# writable by this user: a role must not be able to swap what it is run with.
safe() {
  local p x
  p="$(readlink -f -- "$1")" || die "$1 does not resolve"
  [ -f "$p" ] || die "$1 is not a file"
  for x in "$p" "$(dirname "$p")"; do
    [ ! -w "$x" ] || die "$x is writable by this user; a service runs nothing it could have changed"
    case "$(stat -c %u "$x")" in 0|"$OWNER_UID") ;; *) die "$x is not root's" ;; esac
  done
  printf '%s\n' "$p"
}

# --- the agent, and its restricted call ----------------------------------------
AGENT="$(tr -d '[:space:]' <"$DIR/agent" 2>/dev/null)"
if ! [[ "$AGENT" =~ ^[a-z]{1,16}$ ]] || [ ! -f "$SHARED/conf/agents/$AGENT.conf" ]; then
  die "$DIR/agent names no agent profile ('$AGENT')"
fi
for f in "$SELF" "$SHARED/lib/services.sh" "$SHARED/lib/duty-chairs.sh" "$SHARED/conf/agents/$AGENT.conf" \
         "$SHARED/bin/$SERVER_SCRIPT" "$SHARED/prompts/$ROLE-service.txt"; do
  safe "$f" >/dev/null
done
export HOME="$DIR/home"
# shellcheck disable=SC1090
. "$SHARED/conf/agents/$AGENT.conf"
PATH="$WAKE_PATH"   # whatever the profile prepended (the role's own ~/.local/bin) is not looked in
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
    jq -e '.boxes | type == "array" and length > 0 and all(.[]; type == "string" and test("^[a-z0-9][a-z0-9-]{0,62}$"))' \
      "$STAGED" >/dev/null 2>&1 || die "$STAGED holds no valid list of boxes; no remedy could be checked"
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
umask 077
RUN="$DIR/run"
rm -f "$RUN/prompt" "$RUN/server-state.json" "$RUN/server-state.json.tmp"
printf '%s\n' "$PROMPT" >"$RUN/prompt" || die "could not write $RUN/prompt"

PY="$(safe "$(command -v python3 || echo /usr/bin/python3)")" || exit 1
ENV_BIN="$(safe /usr/bin/env)" || exit 1
BASH_BIN="$(safe /bin/bash)" || exit 1
TIMEOUT_BIN="$(safe "$(command -v timeout || echo /usr/bin/timeout)")" || exit 1
SERVER_PATH="$(safe "$SHARED/bin/$SERVER_SCRIPT")" || exit 1
# The server starts under env -i: whatever the CLI's environment holds, the
# server holds nothing (and re-executes itself empty if it ever does).
jq -n --arg name "$SERVER" --arg env "$ENV_BIN" --arg py "$PY" \
  --arg script "$SERVER_PATH" --arg dir "$DIR" \
  '{mcpServers: {($name): {type: "stdio", command: $env,
     args: ["-i", "PATH=/usr/bin:/bin", $py, "-I", $script, "--dir", $dir]}}}' \
  >"$RUN/mcp.json" || die "could not write $RUN/mcp.json"
bot_cli_service_cmd "$RUN/mcp.json" "$SERVER" "$MODEL" \
  || die "the $AGENT profile declined to build a restricted call" 3
CLI="${CREW_SERVICE_CLI:-${BOT_CLI_SERVICE_CMD[0]}}"
[[ "$CLI" == /* ]] || CLI="$(command -v -- "$CLI")" || die "no ${BOT_CLI_SERVICE_CMD[0]} in $WAKE_PATH"
BOT_CLI_SERVICE_CMD[0]="$(safe "$CLI")" || exit 1
SWITCHES=()
for kv in ${BOT_CLI_SERVICE_ENV[@]+"${BOT_CLI_SERVICE_ENV[@]}"}; do
  [[ "$kv" =~ ^[A-Z][A-Z0-9_]*=[A-Za-z0-9._-]*$ ]] && SWITCHES+=("$kv")
done

# --- the wake ----------------------------------------------------------------------
START="$(date +%s.%N)"
(
  exec 9>&-
  cd "$DIR/work" || exit 1
  # shellcheck disable=SC2016  # the inner script's expansions are its own
  exec "$ENV_BIN" -i HOME="$DIR/home" PATH="$WAKE_PATH" LANG=C.UTF-8 TMPDIR="$DIR/tmp" ${SWITCHES[@]+"${SWITCHES[@]}"} \
    "$BASH_BIN" -c 'IFS= read -r c <"$1" || [ -n "$c" ] || exit 1; export "$2=$c"; unset c; shift 2; exec "$@"' \
    crew-service-cli "$DIR/credential" "$CRED_ENV" "$TIMEOUT_BIN" -k 10 "$TIMEOUT" "${BOT_CLI_SERVICE_CMD[@]}"
) <"$RUN/prompt" >"$RUN/last-wake.out" 2>"$RUN/last-wake.err"
RC=$?
END="$(date +%s.%N)"
FIRST="$(find "$DIR/outbox/new" "$DIR/outbox/cur" -type f -newermt "@$START" -printf '%T@\n' 2>/dev/null | sort -n | head -1)"
COUNT="$(find "$DIR/outbox/new" "$DIR/outbox/cur" -type f -newermt "@$START" 2>/dev/null | wc -l | tr -d ' ')"
jq -n --arg role "$ROLE" --arg fleet "$FLEET" --arg agent "$AGENT" --argjson start "$START" --argjson end "$END" \
  --argjson rc "$RC" --argjson count "$COUNT" --arg first "$FIRST" \
  '{role: $role, fleet: $fleet, agent: $agent, start: $start, end: $end, rc: $rc, messages: $count,
    first_action_s: (if $first == "" then null else (($first | tonumber) - $start) end)}' \
  >"$RUN/last-wake.json" 2>/dev/null || true
echo "crew-service-wake: $ROLE ($FLEET) on $AGENT — rc $RC, $COUNT message(s) for the engine"
exit "$RC"
