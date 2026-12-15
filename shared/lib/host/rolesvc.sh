# shellcheck shell=bash
# shared/lib/host/rolesvc.sh — a host chair's judgment role run as a service,
# from the host (#994). Role-agnostic: the mechanic (mechsvc.sh) and the
# roles after it plug in by a descriptor and a few hooks. Sourced by cli/crew.
# Host-side only.
#
# THE SWITCH, per host, per role and explicit: the role's chair fleet's
# fleet.conf
#
#     <ROLE>_SERVICE_BOX=crew-host          (MECHANIC_SERVICE_BOX, …)
#
# names the box the role's service runs in. Unset (the default), nothing here
# runs for that role and its chair box works as it always has. Set:
#
#   - the tick never wakes the role's box, and never makes it a candidate
#     (tick_run): one answers, not two. A box found running (started by hand)
#     is staged the switch, then drained and stopped once idle
#     (svc_standdown); its own duty stands down while its staged fleet.conf
#     names a service box (shared/lib/duty-chairs.sh);
#   - each host pass (svc_pass ROLE) reads what the role answers (the role's
#     hook), stages it into the service's folder in that box, writes the
#     host's own copy beside it (what the floor checks every message
#     against), and wakes the role once, as its own user, from a clean
#     environment;
#   - the floor of the role's chair fleet collects its outbox and the engine
#     acts on each message as its App.
#
# Unset the switch (`crew <role> service off`) and the box path resumes on
# the next tick: the role's box is a chair candidate again — a retired box
# included, since retiring only stopped it.
#
# THE WAKE is one run of the role's systemd unit in the box (#1040, #1031
# model A): the template crew-svc@.service (shared/conf/systemd), its instance
# the role, Type=oneshot, as the role's user, the wake from env -i:
#
#     ExecStart=/usr/bin/env -i PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 \
#       /opt/crew/shared/bin/crew-service-wake.sh %i host $CREW_SVC_WAKE_ARGS
#
# `env -i` is the MUST of shared/docs/role-services.md: nothing of the
# environment systemd gives the role's user reaches the wake. The PATH given
# is the wake's own allow-list. Each wake, the host (svc_pass):
#   - readies the unit (crew-service-root.sh unit, as root): the instance's
#     drop-ins — its limits (svc_limits) and its deadline (svc_wake_max) in
#     limits.conf, the role's own args in wake.conf — rewritten only when they
#     change, and a failed last run reset;
#   - starts it: `systemctl start --no-block crew-svc@<role>.service` through
#     `box exec`, and records the run in service/wake.run. Nothing of the
#     wake is the tick's: the tick returns, the run goes on in the box's
#     systemd, and no host process waits for it;
#   - reads it on every later pass (svc_settle): `systemctl show` says only
#     whether it runs — a start job on record, or ActiveState activating, is
#     a wake in flight. How it ended is the run's own record, made as root
#     by its ExecStopPost= once it ended, whatever ended it (systemd's
#     $SERVICE_RESULT: success, exit-code, signal, timeout, oom-kill…, with
#     $EXIT_CODE, $EXIT_STATUS and $INVOCATION_ID), read back with the box's
#     boot (crew-service-root.sh result). Never `show`'s Result=: an unloaded
#     or never-run instance reads `Result=success` too. A run with no record,
#     or whose box booted again since it started, or whose box is stopped or
#     gone, was cut off: an interrupted wake (service/interrupted), counted.
#     One at a time per role, and one per BOX across the roles that share it
#     (svc_box_busy): the host box is 2 CPU and 4GiB.
# For a role without a ledger, only a run that ended in success marks what it
# was handed (woken.digest, written when the run is settled): a wake that failed
# is woken again on the next pass. A role with a ledger never writes
# woken.digest: its ledger alone says what was answered.
#
# A HOST SET UP BEFORE #1040 has no unit in its box (and an older tree there).
# `crew <role> init --service` installs both, and records it on the host
# (service/unit.<box>). Without that record the service is NOT woken: the
# role's box answers meanwhile, as with the switch unset (svc_unit_why; the
# tick and stage_fleet_definition in cli/crew), and the tick, `crew <role>
# service` and init say to re-run init.
#
# THE LEDGER, for a role that keeps one (SVC_LEDGER=1): an exit 0 says only
# that the CLI ended well, never which items it answered — it may answer 3 of
# 8 (its turn budget, a refused call). So no item is marked from the wake's
# rc. The FLOOR marks an item handed when it accepts that item's answer
# (floor/services.py mark_handed: the authoritative point, its key appended
# to service/handed). Each pass then, under service/.failures.lock:
#   - prunes `handed` to the keys still open (written whole, by a rename);
#   - settles the last wake: one that ended 0 yet left an item it was handed
#     open and unanswered counts as a failed wake (the backoff below) — the
#     item stays eligible and is staged again, never dropped unsaid; one that
#     answered all it was handed clears the failed wakes. The floor takes a
#     wake's answers from the box's outbox after the wake ends, so a wake
#     that left items unanswered is settled only SVC_SETTLE_GRACE_S (60)
#     after it ended: nothing is staged meanwhile, and an answer still on its
#     way is never counted a failure;
#   - stages only the open items not handed, at most SVC_MAX of them.
# `crew <role> service off|retry|restart` and `init --service` clear the ledger.
#
# THE TREE, /opt/crew in the box: crew's files every service runs from
# (SVC_FILES: all roles', since one box may host several; the unit's template
# among them, installed at /etc/systemd/system), root's and not
# group- or other-writable, with every folder above them root's too — what
# the wake's own checks and the floor's check_tree (floor/services.py)
# require. `crew <role> init --service` installs it, and the agent's CLI on
# the system PATH (/usr/local/bin, root's, 0755), and provisions the role's
# user and folder (shared/lib/services.sh). Upgrades are manual while upgrade
# convergence is off (#1001): re-run `crew <role> init --service` after an
# upgrade, and it installs the tree again, whole: built beside the old one,
# then swapped in by two renames. The CLI is read from the box tenant's
# ~/.local/bin AS THE TENANT (runuser), and only when it is a file of the
# tenant's own inside its home: root reads nothing on the tenant's behalf.
#
# THE BOX is one crew minted for a service (`init --service` records it in
# <chair fleet>/service/minted, with the box's identity — its creation time,
# from `box info` — in minted.<box>.id): never a box on any fleet's roster,
# never one crew did not make for this. THE ROLES SHARE THAT TRUST: one
# role's record lets another role's init install into the same box (it
# copies the record into its own). A record whose box is gone is pruned; a
# box that now has another identity (removed and made again by hand under
# the name) is refused and its record kept. A record from before identities were kept (no .id)
# is trusted once, and takes the identity the box has then.
#
# THE LOGIN the service runs on is the chair member's own `agent:` pool entry
# (shared/lib/host/pool.sh), sent into the folder's `credential` over stdin
# when the box does not hold its current value — never on a command line,
# never read back. Its kind must be the one the wake exports (the agent's
# first env kind: claude's oauth-token).
#
# The host's own files, under the role's chair fleet's definition, service/
# (0700):
#   <role>-staged.json     what it last staged (floor/services.py staged_path)
#   woken.digest           the items (the role's keys) of the last wake that
#                          ended 0
#   handing, handed        the role's per-item ledger, when it keeps one
#                          (SVC_LEDGER): the keys handed to the last wake, and
#                          the keys whose answer the floor accepted
#   minted, minted.<box>.id  the boxes crew minted for the service, one a
#                          line, and each one's identity
#   credential.<box>.digest  the login's digest that box holds (forgotten at
#                          each install: a new folder holds none)
#   wake.run               the run in flight: its box, deadline, start, items'
#                          digest, MemoryMax and the box's boot, until it is
#                          settled
#   wake.box               the box the last run started in (its mtime: when)
#   last-wake.log, last-wake.rc, last-wake.result  the run's journal (its own
#                          invocation's lines), and how it ended: an rc, and
#                          systemd's $SERVICE_RESULT as the run itself recorded
#                          it (or interrupted, or unreachable)
#   unit.<box>             init installed the unit in that box (#1040)
#   no-unit                the switch is set and no unit is on record: what
#                          to run, for Needs you (written by each such pass)
#   wake.failures, gave-up, timed-out, oom-killed, interrupted, .failures.lock
#                          the backoff and its reasons (below)
#   restarted              a restart could not settle the run in flight (its
#                          box did not answer) and kept its ledger: when that
#                          run is settled, it is not counted a failed wake
#                          (svc_settle, svc_ledger) — the operator stopped it.
#                          "<when> <box> <unit> <the run's start>": it holds
#                          for that run alone, and goes wherever handing does
#
# A ROLE plugs in with (see mechsvc.sh):
#   svc_role_<role>                 sets the descriptor: SVC_IN (what it
#                                   answers, plural), SVC_OUT (what it writes,
#                                   plural), SVC_STAGE (the file staged),
#                                   SVC_ONE (one of SVC_IN), SVC_LIST_JQ
#                                   (status: the staged items, by jq), and
#                                   optionally SVC_LEDGER=1 (keep the ledger
#                                   above), SVC_MAX (items a wake, 0: all) and
#                                   SVC_HISTORY (the host keeps that many
#                                   wakes' copies, service/staged.d/<wake>.json:
#                                   a message names its wake, and is checked
#                                   against what that wake was handed)
#   <role>svc_prime HOME (optional) run first, in the tick's own shell
#   <role>svc_blocked HOME (optional) prints why NOTHING the service could
#                                   answer would land (the sentinel: no
#                                   engine App to post as), rc 0; else rc 1.
#                                   Blocked, the pass wakes nothing and
#                                   counts nothing against the wake: it says
#                                   so, and writes service/blocked for Needs
#                                   you; `init --service` refuses
#   <role>svc_items HOME SD         the items waiting, as a JSON array of
#                                   {key, label, …}; 1 when unreadable. With a
#                                   ledger: every OPEN item, handed or not —
#                                   the layer prunes and filters
#   <role>svc_unreadable HOME       said when they could not be read
#   <role>svc_none HOME             said when nothing waits
#   <role>svc_staged HOME BOXES     stdin the items: the staged JSON (SVC_WAKE_ID
#                                   names this wake, for a role that keeps
#                                   a history)
#   <role>svc_wake_extra            sets SVC_WAKE_EXTRA (the wake's own args)
#                                   and SVC_WAKE_NOTE (said in parentheses),
#                                   and optionally SVC_WAKE_TIMEOUT: the
#                                   wake's own --timeout, when it passes one
#                                   past 900 (the unit's deadline is raised to
#                                   outlast it). It may read `staged`, the
#                                   JSON just staged for this wake

SVC_FLEET=host
SVC_TREE=/opt/crew
SVC_BOX_RE='^[a-z0-9][a-z0-9-]{0,62}$'
# The roles that run as services from the host; the host section passes the
# one whose wake started longest ago first (svc_order), ties in this order:
# the sentinel first (its diagnoses are what the mechanic answers), the planner
# last. Each one's descriptor and hooks: sentsvc.sh, mechsvc.sh, plannersvc.sh.
SVC_ROLES="sentinel mechanic planner"
# What the services run from, and nothing else of crew's: the wake, each
# role's MCP server and prompt, the floor's outbox watcher, the root helper,
# the services library, the agent profiles and the unit's template.
SVC_FILES="VERSION shared/bin/crew-service-wake.sh shared/bin/crew-service-root.sh shared/bin/crew-mcp-mechanic.py
shared/bin/crew-mcp-sentinel.py shared/bin/crew-mcp-planner.py shared/bin/crew-service-outbox-watch.py
shared/lib/services.sh shared/conf/agents shared/conf/systemd/crew-svc@.service shared/prompts/mechanic-service.txt
shared/prompts/sentinel-service.txt shared/prompts/planner-service.txt"

# A role is one word of lowercase letters: its user (crew-svc-<role>-host)
# and its switch (<ROLE>_SERVICE_BOX) must read back one way, so a name with
# a hyphen (or anything else) is never a role, even when listed.
svc_is_role() {
  [[ "${1:-}" =~ ^[a-z]{1,16}$ ]] || return 1
  case " $SVC_ROLES " in *" $1 "*) return 0 ;; *) return 1 ;; esac
}

# svc_role ROLE — the descriptor: SVC_USER, SVC_KEY (the switch), SVC_UPPER,
# then the role's own (svc_role_<role>: SVC_IN, SVC_ONE, SVC_OUT, SVC_STAGE,
# SVC_LIST_JQ).
svc_role() {
  svc_is_role "$1" || return 1
  SVC_UPPER="${1^^}"; SVC_USER="crew-svc-$1-$SVC_FLEET"; SVC_KEY="${SVC_UPPER}_SERVICE_BOX"
  SVC_LEDGER=0; SVC_MAX=0; SVC_HISTORY=0
  "svc_role_$1"
}

svc_dir_of() { printf '%s/%s\n' "$(fleets_dir)" "$1"; }   # ROLE — its chair fleet's definition

# svc_box ROLE [DIR] — the switch's box, or nothing: unset, or not a box name
# (read as floor/services.py reads it: the last assignment, `export` and
# quotes off).
svc_box() {
  local role="$1" dir="${2:-}" key v
  [ -n "$dir" ] || dir="$(svc_dir_of "$role")"
  key="${role^^}_SERVICE_BOX"
  v="$(sed -n -E "s/^[[:space:]]*(export[[:space:]]+)?$key=//p" "$dir/fleet.conf" 2>/dev/null | tail -1 | tr -d '\r')"
  v="${v%"${v##*[![:space:]]}"}"
  case "$v" in \"*\"|\'*\') v="${v:1:${#v}-2}" ;; esac
  [[ "$v" =~ $SVC_BOX_RE ]] && printf '%s\n' "$v"
  return 0
}

# svc_switch_write ROLE DIR [BOX] — fleet.conf without any <ROLE>_SERVICE_BOX
# line, then BOX's (none: unset). The ONE writer of every role's switch, the
# mechanic's too, on #1022's helpers (shared/lib/host/fleetconf.sh, sourced
# by cli/crew):
#   - under the fleet's .config.lock (fleetconf_with_lock), held from the read
#     to the rename: a `crew config set` racing it never loses its change, nor
#     this one. rc 75, said, when another writer holds it. The lock is taken
#     as #1022 takes it — alone: never while the host maintenance lock or a
#     service's .failures.lock is held (init lets the host lock go first);
#   - above crew config's managed block (FLEETCONF_MARK) when the file has
#     one, else at its end: a hand line below the marker has every `crew
#     config set` refused. A switch line already INSIDE the block is not
#     crew's to move: refused (rc 2), said, nothing written;
#   - written whole beside the file a link names (fleetconf_temp), and renamed
#     over it with its mode, owner and group (fleetconf_install: rc 3, said,
#     when a write would hand it to another), fsynced;
#   - journalled in .config-journal.log as crew config's writes are.
svc_switch_write() { fleetconf_with_lock "$2" svc_switch_write_locked "$@"; }
svc_switch_write_locked() {
  local role="$1" dir="$2" conf="$2/fleet.conf" tmp key="${1^^}_SERVICE_BOX" before
  if [ ! -e "$conf" ]; then
    echo "crew: the $role fleet has no fleet.conf ($conf) — nothing written; crew $role init makes the fleet" >&2
    return 1
  fi
  if awk -v m="$FLEETCONF_MARK" -v re="^[[:space:]]*(export[[:space:]]+)?$key=" '
       $0 == m { s = 1; next } s && $0 ~ re { f = 1 } END { exit !f }' "$conf" 2>/dev/null; then
    echo "crew: $key sits below '$FLEETCONF_MARK' in $conf, in the block crew config owns — nothing written; move that line above the marker by hand" >&2
    return 2
  fi
  tmp="$(fleetconf_temp "$conf")" || return 1
  before="$(sed -n -E "s/^[[:space:]]*(export[[:space:]]+)?$key=//p" "$conf" 2>/dev/null | tail -1)"
  if ! { grep -vE "^[[:space:]]*(export[[:space:]]+)?$key=|^# The $role runs as a service" "$conf" 2>/dev/null || true; } \
       | awk -v m="$FLEETCONF_MARK" -v role="$role" -v key="$key" -v box="${3:-}" '
           function put() { if (box != "" && !done) { print "# The " role " runs as a service in this box (#994): crew " role " service off returns it to its box."; print key "=" box }; done = 1 }
           $0 == m { put() } { print } END { put() }' >"$tmp"; then
    rm -f "$tmp"; return 1
  fi
  fleetconf_install "$tmp" "$conf" || return $?
  fleetconf_journal "$dir/.config-journal.log" "$(date -u '+%Y-%m-%dT%H:%M:%SZ') service $([ -n "${3:-}" ] && echo set || echo unset) $(fleetconf_actor) key=$key before=$(fleetconf_q "$before") after=$(fleetconf_q "${3:-}")" 2>/dev/null || true
}

# svc_unit_why ROLE [DIR] — nothing when the role's service may be woken as
# its unit, or the switch is unset; else why not, with what to run. A host
# set up before #1040 has no unit in its service's box (nor the tree that
# readies it): init installs both and records it (service/unit.<box>). The
# record is the host's own, read without a box call: the tick and the chair's
# staging ask it every pass, and while it is missing the role's box answers,
# as with the switch unset.
svc_unit_why() {
  local role="$1" dir="${2:-}" box
  [ -n "$dir" ] || dir="$(svc_dir_of "$role")"
  box="$(svc_box "$role" "$dir")"
  [ -n "$box" ] || return 0
  [ ! -f "$dir/service/unit.$box" ] || return 0
  echo "the $role service in $box has no systemd unit yet (it was set up before #1040) — re-run: crew $role init --service"
}

svc_state_dir() { # DIR
  ( umask 077; mkdir -p "$1/service" ) && printf '%s/service\n' "$1"
}

# svc_root BOX ARGS... — crew-service-root.sh in BOX, AS ROOT on purpose
# (provisioning and staging are root's), run directly from a clean
# environment: never a shell, never the host's environment. stdin passes.
svc_root() {
  local box="$1"; shift
  box exec "$box" -- /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin "$SVC_TREE/shared/bin/crew-service-root.sh" "$@"
}

# svc_unit ROLE — the role's unit, the template's instance.
svc_unit() { printf 'crew-svc@%s.service\n' "$1"; }

# svc_systemctl BOX ARGS... — systemctl in BOX, as root, run directly from a
# clean environment, bounded: a wedged box never holds the tick.
svc_systemctl() {
  local box="$1"; shift
  timeout -k 5 "${SVC_BOX_CALL_S:-60}" box exec "$box" -- /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin systemctl "$@" </dev/null
}

# svc_payload — the tree's files, as base64 of a gzipped tar.
svc_payload() {
  # shellcheck disable=SC2086  # the list is words, on purpose
  tar -C "$CREW_ROOT" -cz $SVC_FILES | base64 -w0
}

# svc_install_script ROLE AGENT PAYLOAD — the box's half of the install, as
# text, run as root through the root door (`box root BOX`, stdin). Written to
# be read, like box_mint_converge_script: a fixture pins each step.
svc_install_script() {
  local role="$1" agent="$2" payload="$3" user="crew-svc-$1-$SVC_FLEET"
  cat <<EOF
set -eu
umask 022
export DEBIAN_FRONTEND=noninteractive
command -v python3 >/dev/null && command -v jq >/dev/null && command -v flock >/dev/null && command -v runuser >/dev/null \\
  || { apt-get update -qq && apt-get install -y -qq python3 jq util-linux >/dev/null; }
# Every folder above the tree is root's and nobody else may write it: the wake
# and the floor refuse a tree any other user could swap.
for d in / /usr /usr/local /usr/local/bin; do
  [ -d "\$d" ] && [ ! -L "\$d" ] && [ "\$(stat -c %u "\$d")" = 0 ] && [ \$(( 0\$(stat -c %a "\$d") & 022 )) -eq 0 ] \\
    || { echo "crew-install: \$d is not root's alone (a link, another owner, or group/other-writable) — nothing installed" >&2; exit 1; }
done
[ ! -L /opt ] || { echo "crew-install: /opt is a link — nothing installed" >&2; exit 1; }
install -d -m 0755 -o root -g root /opt
[ ! -L $SVC_TREE ] || { echo "crew-install: $SVC_TREE is a link — nothing installed" >&2; exit 1; }
rm -rf $SVC_TREE.new $SVC_TREE.old
install -d -m 0755 -o root -g root $SVC_TREE.new
printf '%s' '$payload' | base64 -d | tar --no-same-owner --no-same-permissions -C $SVC_TREE.new -xz
chown -R root:root $SVC_TREE.new
chmod -R go-w $SVC_TREE.new
if [ -d $SVC_TREE ]; then mv $SVC_TREE $SVC_TREE.old; fi
mv $SVC_TREE.new $SVC_TREE
rm -rf $SVC_TREE.old
# The agent's CLI on the system PATH, root's: the wake runs nothing the role
# (or the box's tenant) could change. The tenant's own copy is where rig put it
# (~/.local/bin/$agent, a link into ~/.local/share): only a file of the
# tenant's own, inside its home, with no other name, and READ AS THE TENANT —
# a link swapped in after these checks reads only what the tenant may.
home="\$(getent passwd $agent | cut -d: -f6)"
uid="\$(getent passwd $agent | cut -d: -f3)"
if [ -n "\$home" ] && [ -n "\$uid" ] && { [ -e "\$home/.local/bin/$agent" ] || [ -L "\$home/.local/bin/$agent" ]; }; then
  cli="\$(readlink -f "\$home/.local/bin/$agent" 2>/dev/null || true)"
  case "\$cli" in "\${home%/}"/*) ;; *) echo "crew-install: the tenant's ~/.local/bin/$agent leads outside its home (\${cli:-nowhere}) — nothing installed" >&2; exit 1 ;; esac
  [ -f "\$cli" ] && [ ! -L "\$cli" ] || { echo "crew-install: \$cli is not a regular file — nothing installed" >&2; exit 1; }
  [ "\$(stat -c %u "\$cli")" = "\$uid" ] || { echo "crew-install: \$cli is not the tenant's own (owner uid \$(stat -c %u "\$cli"), the tenant's \$uid) — nothing installed" >&2; exit 1; }
  [ "\$(stat -c %h "\$cli")" = 1 ] || { echo "crew-install: \$cli has another name (a hard link) — nothing installed" >&2; exit 1; }
  rm -f /usr/local/bin/$agent.new
  ( umask 077; /usr/bin/env -i /usr/sbin/runuser -u $agent -- /usr/bin/cat -- "\$cli" >/usr/local/bin/$agent.new ) \\
    || { rm -f /usr/local/bin/$agent.new; echo "crew-install: \$cli could not be read as $agent — nothing installed" >&2; exit 1; }
  chown root:root /usr/local/bin/$agent.new
  chmod 0755 /usr/local/bin/$agent.new
  mv -f /usr/local/bin/$agent.new /usr/local/bin/$agent
elif [ -x /usr/local/bin/$agent ] && [ "\$(stat -c %u /usr/local/bin/$agent)" = 0 ]; then
  echo "crew-install: no $agent in the tenant's ~/.local/bin — keeping /usr/local/bin/$agent"
else
  echo "crew-install: no $agent CLI to install (the tenant's ~/.local/bin/$agent is missing) — converge the box (rig bootstrap $agent-box)" >&2; exit 1
fi
$SVC_TREE/shared/bin/crew-service-root.sh provision $role $SVC_FLEET
printf '%s\n' $agent | $SVC_TREE/shared/bin/crew-service-root.sh stage $role $SVC_FLEET agent
# The unit its runs are (#1040): the template, root's, and systemd reloaded.
$SVC_TREE/shared/bin/crew-service-root.sh install-unit
echo "crew-install: ok \$(cat $SVC_TREE/VERSION) — $SVC_TREE, /usr/local/bin/$agent, $user, crew-svc@$role.service"
EOF
}

# svc_cred_kind AGENT — the env kind the wake exports the login as: the
# profile's first `kind:env:VAR`.
svc_cred_kind() {
  local spec s
  spec="$(sed -n 's/^AGENT_CRED_KINDS="\(.*\)"$/\1/p' "$CREW_ROOT/shared/conf/agents/$1.conf" 2>/dev/null | tail -1)"
  for s in $spec; do
    case "$s" in *:env:*) printf '%s\n' "${s%%:*}"; return 0 ;; esac
  done
  return 1
}

# svc_member DIR — "name agent" of the chair's member.
svc_member() {
  awk '!/^[[:space:]]*(#|$)/ {print $1, $2; exit}' "$1/fleet.roster" 2>/dev/null
}

# svc_credential ROLE DIR BOX — the member's agent login into the service's
# folder when the box does not hold its current value. Says why on stdout and
# returns 1 when there is none to send, or it was refused.
svc_credential() (
  local role="$1" dir="$2" box="$3" name agent entry kind want have sd
  read -r name agent <<<"$(svc_member "$dir")"
  # Read by pool.sh's roster_creds_of and pool_dir, in this subshell only.
  # shellcheck disable=SC2034
  CONFIG_DIR="$dir"
  # shellcheck disable=SC2034
  ROSTER="$dir/fleet.roster"
  entry="$(roster_creds_of "$name" | grep '^agent:' | head -1)"
  if [ -z "$entry" ] || ! pool_entry_exists "$entry"; then
    echo "no agent login is assigned to $name (crew --fleet $role creds assign $name agent:<entry>)"; exit 1
  fi
  kind="$(pool_meta "$entry" kind)"
  if [ "$kind" != "$(svc_cred_kind "$agent")" ]; then
    echo "$entry is a '$kind' login; the service runs on its agent's '$(svc_cred_kind "$agent")' ($agent setup-token)"; exit 1
  fi
  sd="$(svc_state_dir "$dir")" || exit 1
  want="$(pool_want_digest "$entry")"
  have="$(cat "$sd/credential.$box.digest" 2>/dev/null)"
  [ "$want" != "$have" ] || exit 0
  if ! svc_root "$box" stage "$role" "$SVC_FLEET" credential <"$(pool_entry_path "$entry")/secret" >/dev/null 2>&1; then
    echo "$entry could not be staged into $box"; exit 1
  fi
  printf '%s\n' "$want" >"$sd/credential.$box.digest"
  echo "sent $entry"
)

# svc_awake_watcher SD — a wake a host from before #1040 started, under its
# host-side watcher (wake.pid), still running: an upgrade never starts a run
# beside it.
svc_awake_watcher() {
  local pid cmd
  pid="$(cat "$1/wake.pid" 2>/dev/null)"
  [[ "$pid" =~ ^[0-9]+$ ]] && kill -0 "$pid" 2>/dev/null || return 1
  cmd="$(tr '\0' ' ' <"/proc/$pid/cmdline" 2>/dev/null)" || return 1
  [[ "$cmd" == *crew-service-wake* ]]
}

# svc_run_state BOX UNIT — the unit's run, by `systemctl show` in BOX:
# `running` (a start job on record — queued or running — or the oneshot
# still activating), else `stopped <LoadState>`. Never how a run ended: an
# unloaded or never-run instance reads `inactive`, `Result=success` too, so
# that is the run's own record's (svc_ended). 1 when BOX did not answer.
svc_run_state() {
  local out load active job
  out="$(svc_systemctl "$1" show -p LoadState -p ActiveState -p Job "$2" 2>/dev/null)" || return 1
  load="$(sed -n 's/^LoadState=//p' <<<"$out")"; active="$(sed -n 's/^ActiveState=//p' <<<"$out")"
  job="$(sed -n 's/^Job=//p' <<<"$out")"
  [ -n "$load" ] && [ -n "$active" ] || return 1
  case "$active" in activating|deactivating|reloading) echo running; return 0 ;; esac
  [ -z "$job" ] || { echo running; return 0; }
  echo "stopped $load"
}

# svc_ended BOX ROLE — the last run's own record of how it ended, and the
# box's boot, by the root helper in BOX (`result`, bounded): two lines,
# `boot=<id>` and `ended=<SERVICE_RESULT> <EXIT_CODE> <EXIT_STATUS>
# <INVOCATION_ID>` (empty: none). 1 when BOX did not answer.
svc_ended() {
  timeout -k 5 "${SVC_BOX_CALL_S:-60}" box exec "$1" -- /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin \
    "$SVC_TREE/shared/bin/crew-service-root.sh" result "$2" </dev/null 2>/dev/null
}

# svc_box_gone BOX — BOX is stopped, or there is no such box: nothing of a
# run in it is still going (box_state; 1 when that cannot be told).
svc_box_gone() {
  declare -F box_state >/dev/null || return 1
  case "$(box_state "$1")" in stopped|"?") return 0 ;; *) return 1 ;; esac
}

# svc_awake SD — a wake in flight: the run service/wake.run records has not
# ended in its box (or a run whose box does not answer, unless the box is
# stopped or gone: nothing is started beside a run nobody can see), or a
# watcher from before #1040 still runs.
svc_awake() {
  local wbox unit _r st
  if [ -f "$1/wake.run" ] && read -r wbox unit _r 2>/dev/null <"$1/wake.run"; then
    if st="$(svc_run_state "$wbox" "$unit")"; then [ "$st" = running ]; return; fi
    ! svc_box_gone "$wbox"; return
  fi
  svc_awake_watcher "$1"
}

# THE DEADLINE is systemd's (#1040): the unit's TimeoutStartSec= — a
# oneshot's run is its start, so RuntimeMaxSec= would not bound it — set to
# SVC_WAKE_MAX_S (CREW_SVC_WAKE_MAX_S, 1800) in the instance's limits.conf.
# Past it systemd ends every process of the run (TERM, then KILL
# TimeoutStopSec=30 later: the run's cgroup, so nothing of the role's user is
# left) and says Result=timeout — systemd's own clock and its own word, never
# the host's guess from an rc and the wall clock (#1037). A timeout is
# recorded in service/timed-out: a failed wake, said in the tick, `crew
# <role> service` and Needs you until a wake does its work or a person clears
# it. The wake's own timeout (900s) ends it with an ordinary exit-code.
#
# SVC_WAKE_MAX_S must outlast the wake's own limit, its KILL grace and a
# margin (SVC_WAKE_MIN_S: 900 + 10 + 50, fixed): a value that is no whole
# number, or under that, is said in the tick and the default used.
SVC_WAKE_MAX_DEFAULT=1800
SVC_WAKE_MIN_S=960
# svc_wake_max ROLE — sets SVC_WAKE_MAX_S from CREW_SVC_WAKE_MAX_S, checked; says
# (stdout, the tick's) when the value was refused.
svc_wake_max() {
  local v="${CREW_SVC_WAKE_MAX_S:-}"
  SVC_WAKE_MAX_S="$SVC_WAKE_MAX_DEFAULT"
  [ -n "$v" ] || return 0
  if [[ "$v" =~ ^[1-9][0-9]{0,6}$ ]] && [ "$v" -ge "$SVC_WAKE_MIN_S" ]; then SVC_WAKE_MAX_S="$v"; return 0; fi
  echo "  $1 service: CREW_SVC_WAKE_MAX_S=${v:0:20} is not a whole number of seconds of at least $SVC_WAKE_MIN_S (the wake's own 900s, its 10s KILL grace and a margin) — the default ${SVC_WAKE_MAX_DEFAULT}s is used"
}

# THE LIMITS of a run (#1040), the same defaults for every role, from the
# role's chair fleet's settings (`crew config`, shared/lib/host/fleetconf.sh):
#   <ROLE>_SVC_MEMORY_HIGH, else SVC_MEMORY_HIGH (50%)  MemoryHigh=: past it
#                                                       the run is throttled
#   <ROLE>_SVC_MEMORY_MAX,  else SVC_MEMORY_MAX  (60%)  MemoryMax=: past it
#                                                       the run is killed
#                                                       (Result=oom-kill)
#   <ROLE>_SVC_CPU_WEIGHT,  else SVC_CPU_WEIGHT  (100)  CPUWeight=: a fair
#                                                       share under contention
# A percentage is of the box's memory. No CPUQuota: a cap would waste the
# box's idle cores. A value crew config would refuse is said in the tick and
# the default used.
SVC_LIMIT_DEFAULTS="MEMORY_HIGH=50% MEMORY_MAX=60% CPU_WEIGHT=100"

# svc_conf DIR KEY — KEY as the fleet at DIR reads it: the last assignment,
# fleet.conf after the shipped defaults, `export` and quotes off.
svc_conf() {
  { sed -n -E "s/^[[:space:]]*(export[[:space:]]+)?$2=//p" "$CREW_ROOT/shared/conf/fleet.defaults.conf" 2>/dev/null
    sed -n -E "s/^[[:space:]]*(export[[:space:]]+)?$2=//p" "$1/fleet.conf" 2>/dev/null
  } | tail -1 | tr -d "\"'\r"
}

# svc_limits ROLE DIR — sets SVC_LIM_MEMORY_HIGH, SVC_LIM_MEMORY_MAX and
# SVC_LIM_CPU_WEIGHT: the role's own key, else the fleet's, else the shipped
# default. A value crew config would refuse is said (stdout, the tick's) and
# passed over for the next.
svc_limits() {
  local role="$1" dir="$2" pair name key v got
  for pair in $SVC_LIMIT_DEFAULTS; do
    name="${pair%%=*}"; got="${pair#*=}"
    for key in "${role^^}_SVC_$name" "SVC_$name"; do
      v="$(svc_conf "$dir" "$key")"
      [ -n "$v" ] || continue
      if fleetconf_valid "$key" "$v"; then got="$v"; break; fi
      echo "  $role service: $key=${v:0:20} is not a value it takes ($(fleetconf_hint "$key")) — passed over"
    done
    printf -v "SVC_LIM_$name" '%s' "$got"
  done
  # A MemoryHigh above the MemoryMax (written by hand: crew config refuses
  # it): said, and the shipped pair used.
  if ! fleetconf_services service_mem_pair "$SVC_LIM_MEMORY_HIGH" "$SVC_LIM_MEMORY_MAX"; then
    echo "  $role service: MemoryHigh=$SVC_LIM_MEMORY_HIGH is above MemoryMax=$SVC_LIM_MEMORY_MAX — passed over for the shipped $(svc_limit_default MEMORY_HIGH) and $(svc_limit_default MEMORY_MAX)"
    SVC_LIM_MEMORY_HIGH="$(svc_limit_default MEMORY_HIGH)"; SVC_LIM_MEMORY_MAX="$(svc_limit_default MEMORY_MAX)"
  fi
}
svc_limit_default() { local p; for p in $SVC_LIMIT_DEFAULTS; do [ "${p%%=*}" != "$1" ] || echo "${p#*=}"; done; }

# How long past its deadline a run whose box does not answer still counts as
# in flight. Then it is settled as one that ran past it: the box is wedged.
SVC_UNREACHABLE_GRACE_S=300

# svc_settle ROLE SD — the run service/wake.run records, settled once it has
# ended: its journal in last-wake.log, how it ended in last-wake.rc (its
# exit status; 124 for a timeout, 137 for an OOM kill, 128+N for signal N)
# and last-wake.result (systemd's Result=), and a failed wake counted. A wake
# that ended in success marks what it was handed (woken.digest) and clears
# the count ONLY for a role without a ledger: with one (SVC_LEDGER=1), the
# ledger's settling decides (THE LEDGER, above). The lock not had in
# CREW_SVC_SETTLE_LOCK_S (30) is said in the wake's log, and the count written
# anyway: a failed wake is never lost. Returns 0 when no run is in flight
# (any that ended is recorded), 2 while one runs, 3 while one runs whose box
# does not answer. Says (stdout, the tick's) how a failed run ended.
svc_settle() {
  local role="$1" sd="$2" wbox unit max at digest memmax boot st load out nboot ended result code status inv rc why
  if [ ! -f "$sd/wake.run" ]; then
    if svc_awake_watcher "$sd"; then return 2; fi
    return 0
  fi
  read -r wbox unit max at digest memmax boot 2>/dev/null <"$sd/wake.run"
  local at0="$at"
  [[ "$max" =~ ^[0-9]+$ ]] || max="$SVC_WAKE_MAX_DEFAULT"
  [[ "$at" =~ ^[0-9]+$ ]] || at=0
  result=""
  if st="$(svc_run_state "$wbox" "$unit")"; then
    [ "$st" != running ] || return 2
    load="${st#stopped }"
    if ! out="$(svc_ended "$wbox" "$role")" || ! grep -q '^boot=' <<<"$out"; then
      # It ran, the box answers systemctl, but not the helper: said once it
      # is past its deadline's grace as the box answering nothing would be.
      [ $(( $(date +%s) - at )) -ge $(( max + SVC_UNREACHABLE_GRACE_S )) ] || return 3
      result=unreachable
    fi
  elif svc_box_gone "$wbox"; then
    result=interrupted; why="$wbox is $(box_state "$wbox" | sed 's/^?$/gone/') — the run ended with it"
  else
    [ $(( $(date +%s) - at )) -ge $(( max + SVC_UNREACHABLE_GRACE_S )) ] || return 3
    result=unreachable
  fi
  if [ -z "$result" ]; then
    nboot="$(sed -n 's/^boot=//p' <<<"$out" | head -1)"
    ended="$(sed -n 's/^ended=//p' <<<"$out" | head -1)"
    read -r result code status inv <<<"$ended"
    if [ -n "$boot" ] && [ "$nboot" != "$boot" ]; then
      result=interrupted; why="$wbox restarted while it ran (its boot is not the run's) — it never ended on its own"
    elif [ -z "$result" ]; then
      result=interrupted
      if [ "$load" != loaded ]; then why="its unit is $load in $wbox — nothing ran to its end"
      else why="it left no record of how it ended in $wbox (its systemd or the box restarted, or it never ran)"; fi
    fi
  fi
  local raw="${status:-}" rst="" _t rbox runit rat
  # The restart's mark holds for the run it could not settle, and for no
  # other: one left by a run settled meanwhile (its ledger dropped on a path
  # that kept it) is dropped here, and this run counted as any other.
  if read -r _t rbox runit rat 2>/dev/null <"$sd/restarted"; then
    if [ "$rbox $runit $rat" = "$wbox $unit $at0" ]; then rst=1; else rm -f "$sd/restarted"; fi
  fi
  [[ "${status:-}" =~ ^[0-9]+$ ]] || status="$(kill -l "${status:-}" 2>/dev/null)" || status=""  # Decision-path empty fallback: neither a number nor a signal name, so read as 0 just below (the record is said whole in last-wake.log)
  [[ "$status" =~ ^[0-9]+$ ]] || status=0
  case "$result" in
    success) rc=0; why="" ;;
    exit-code) rc="$status"; [ "$rc" -ne 0 ] || rc=1; why="it exited $status" ;;
    signal|core-dump) rc=$((128 + status)); why="it was ended by signal $status" ;;
    timeout) rc=124; why="it ran past its deadline (${max}s), and systemd stopped it" ;;
    oom-kill) rc=137; why="it was killed for memory (MemoryMax=${memmax:-?})" ;;
    unreachable) rc=124; why="$wbox did not answer for ${SVC_UNREACHABLE_GRACE_S}s past its deadline (${max}s) — the box may be wedged" ;;
    interrupted) rc=1 ;;
    *) rc=1; why="systemd says $result" ;;
  esac
  {
    case "$result" in
      unreachable|interrupted) ;;
      *) # Its own journal: this run's lines (its invocation), else the unit's since it started.
         if [[ "${inv:-}" =~ ^[0-9a-f]{32}$ ]]; then set -- "_SYSTEMD_INVOCATION_ID=$inv"; else set -- -u "$unit" --since "@$at"; fi
         timeout -k 5 "${SVC_BOX_CALL_S:-60}" box exec "$wbox" -- /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin \
           journalctl "$@" -n 60 -o cat --no-pager </dev/null 2>/dev/null ;;
    esac
    echo "crew-service-settle: $unit in $wbox ended: Result=$result${code:+ EXIT_CODE=$code EXIT_STATUS=$raw} (rc $rc)${why:+ — $why}"
  } >"$sd/last-wake.log"
  {
    flock -w "${CREW_SVC_SETTLE_LOCK_S:-30}" 9 \
      || echo "crew-service-settle: $sd/.failures.lock not had in ${CREW_SVC_SETTLE_LOCK_S:-30}s — how the wake ended is recorded without it" >>"$sd/last-wake.log"
    printf '%s\n' "$rc" >"$sd/last-wake.rc"
    printf '%s\n' "$result" >"$sd/last-wake.result"
    [ -n "$rst" ] || case "$result" in
      timeout|unreachable) printf '%s %s %s\n' "$(date +%s)" "$max" "$wbox" >"$sd/timed-out" ;;
      oom-kill) printf '%s %s %s\n' "$(date +%s)" "${memmax:-?}" "$wbox" >"$sd/oom-killed" ;;
      interrupted) printf '%s %s %s\n' "$(date +%s)" "$wbox" "$why" >"$sd/interrupted" ;;
    esac
    if [ -n "$rst" ]; then
      # A run a restart stopped (or could not reach): the operator's act,
      # never a failed wake. With a ledger, svc_ledger settles what it left
      # (and drops the mark); without one, it is dropped here.
      [ "$SVC_LEDGER" = 1 ] || rm -f "$sd/restarted"
    elif [ "$rc" -eq 0 ] && [ "$SVC_LEDGER" = 1 ]; then
      :
    elif [ "$rc" -eq 0 ]; then
      printf '%s\n' "$digest" >"$sd/woken.digest"; rm -f "$sd/wake.failures" "$sd/gave-up" "$sd/timed-out" "$sd/oom-killed" "$sd/interrupted"
    else
      local n=0 c
      read -r c _ 2>/dev/null <"$sd/wake.failures" && [[ "$c" =~ ^[0-9]+$ ]] && n=$c
      printf '%s %s\n' "$((n + 1))" "$(date +%s)" >"$sd/wake.failures"
    fi
    rm -f "$sd/wake.run"
  } 9>>"$sd/.failures.lock"
  if [ -n "$rst" ]; then
    [ -z "$why" ] || echo "  $role service: its last wake, stopped by a restart, ended — $why; not counted as a failed wake (its output: $sd/last-wake.log)"
  else
    [ -z "$why" ] || echo "  $role service: its last wake failed — $why (its output: $sd/last-wake.log)"
  fi
  return 0
}

# The backoff after failed wakes: the waits after the 1st, 2nd, 3rd...
# failure IN A ROW, in seconds, whatever items each wake was handed (the
# sentinel updates its diagnoses in place: a count per set would buy every
# update a fresh run of sessions). Past the last wait the host gives up —
# said in the tick, `crew <role> service` and Needs you — until a person
# clears it (`crew <role> service retry`, `init --service`, `service off`).
# Only a wake that ends in success (with a ledger: one that answered all it
# was handed) clears it on its own. A wake that times out costs
# a whole session on the subscription: never every tick, never forever.
# CREW_<ROLE>_WAKE_BACKOFF overrides (the suite).
SVC_BACKOFF_DEFAULT="300 900 3600 14400"

# svc_timed_out_line ROLE SD PREFIX — the last wake's deadline, said, when it
# ran past it (service/timed-out, svc_settle's).
svc_timed_out_line() {
  local at max wbox
  read -r at max wbox 2>/dev/null <"$2/timed-out" || return 0
  [[ "$at" =~ ^[0-9]+$ ]] || return 0
  echo "${3}a wake ran past its deadline (${max}s) in ${wbox:-its box} at $(date -u -d "@$at" +%Y-%m-%dT%H:%MZ) and was stopped — counted as a failed wake (Needs you; crew $1 service retry clears it)"
}

# svc_oom_line ROLE SD PREFIX — the last wake killed for memory, said
# (service/oom-killed, svc_settle's: systemd's Result=oom-kill).
svc_oom_line() {
  local at mx wbox
  read -r at mx wbox 2>/dev/null <"$2/oom-killed" || return 0
  [[ "$at" =~ ^[0-9]+$ ]] || return 0
  echo "${3}a wake was killed for memory (MemoryMax=${mx:-?}) in ${wbox:-its box} at $(date -u -d "@$at" +%Y-%m-%dT%H:%MZ) — counted as a failed wake (Needs you; crew config set $1 ${1^^}_SVC_MEMORY_MAX=… raises it, crew $1 service retry clears it)"
}

# svc_interrupted_line ROLE SD PREFIX — the last wake cut off before it ended
# on its own (service/interrupted, svc_settle's: no record of its end, a
# restarted or stopped box).
svc_interrupted_line() {
  local at wbox why
  read -r at wbox why 2>/dev/null <"$2/interrupted" || return 0
  [[ "$at" =~ ^[0-9]+$ ]] || return 0
  echo "${3}a wake was cut off in ${wbox:-its box} at $(date -u -d "@$at" +%Y-%m-%dT%H:%MZ): ${why:-it never ended on its own} — counted as a failed wake (Needs you; crew $1 service retry clears it)"
}

svc_backoff_waits() { # ROLE — the waits, as words
  local v="CREW_${1^^}_WAKE_BACKOFF"
  printf '%s\n' "${!v:-$SVC_BACKOFF_DEFAULT}"
}

# svc_failures SD — "<count> <epoch of the last>" of the failed wakes in a
# row, or "0 0".
svc_failures() {
  local c at
  if read -r c at 2>/dev/null <"$1/wake.failures" && [[ "$c" =~ ^[0-9]+$ ]] && [[ "$at" =~ ^[0-9]+$ ]]; then
    echo "$c $at"
  else
    echo "0 0"
  fi
}

# svc_clear_failures ROLE SD [keep-ledger] — a person's word: the count, the
# give-up, the last wake's digest and the ledger gone. Under
# service/.failures.lock, as every write of them is: a retry landing while a
# tick decides is never undone by that tick. With keep-ledger (a restart
# whose last wake ended within SVC_SETTLE_GRACE_S) the ledger stays: the
# floor may still be taking that wake's answers, and an item it answers is
# never staged again for one it already answered.
# Fails (1), said on stderr naming the lock, when the lock cannot be taken.
svc_clear_failures() {
  # The ledger too: a person asked for a fresh start, so every open item is
  # staged again.
  local -a ledger=("$2/handed" "$2/handing" "$2/restarted")
  [ "${3:-}" != keep-ledger ] || ledger=()
  if ! { flock -w 30 9 && rm -f "$2/wake.failures" "$2/gave-up" "$2/timed-out" "$2/oom-killed" "$2/interrupted" "$2/blocked" "$2/no-unit" "$2/woken.digest" ${ledger[@]+"${ledger[@]}"}; } 9>>"$2/.failures.lock" 2>/dev/null; then
    echo "$1 service: could not take $2/.failures.lock (not writable, or held over 30s) — the failed wakes are NOT cleared; run it again" >&2
    return 1
  fi
}

# svc_backoff ROLE SD — nothing when a wake may run now; else why not:
# `wait <epoch it may>` or `gave-up <count>`.
svc_backoff() {
  local c at waits w
  read -r c at <<<"$(svc_failures "$2")"
  [ "$c" -gt 0 ] || return 0
  read -r -a waits <<<"$(svc_backoff_waits "$1")"
  if [ "$c" -gt "${#waits[@]}" ]; then echo "gave-up $c"; return 0; fi
  w="${waits[$((c - 1))]}"
  [ "$(date +%s)" -ge $((at + w)) ] || echo "wait $((at + w))"
}

# svc_boxes — every project fleet's member, as a JSON array: the boxes a
# service's answer may name (chairs never).
svc_boxes() {
  local id dir
  while IFS=$'\t' read -r id dir; do
    [ -n "$id" ] || continue
    sched_is_chair "$id" && continue
    awk '!/^[[:space:]]*(#|$)/ {print $1}' "$dir/fleet.roster" 2>/dev/null
  done < <(sched_fleets) | sort -u | jq -R . | jq -cs .
}

# svc_box_busy BOX [ROLE] — the role (other than ROLE) whose wake is in flight
# in BOX, or nothing: one wake at a time per box, across the roles sharing it.
# The box a wake runs in is the one it was started in (service/wake.box),
# whatever the switch says since: `service off` during a wake leaves it
# running there.
svc_box_busy() {
  local r d wb
  for r in $SVC_ROLES; do
    [ "$r" != "${2:-}" ] || continue
    d="$(svc_dir_of "$r")"
    svc_awake "$d/service" || continue
    wb="$(cat "$d/service/wake.box" 2>/dev/null)" || wb=""  # Decision-path empty fallback: no record (a wake from before it was kept) falls back to the switch below
    [ -n "$wb" ] || wb="$(svc_box "$r" "$d")"
    if [ "$wb" = "$1" ]; then printf '%s\n' "$r"; return 0; fi
  done
  return 1
}

# svc_order — SVC_ROLES, the role whose last wake started longest ago first
# (never woken: first of all; ties keep SVC_ROLES's order). One wake a box:
# the role passed first wakes, and the other waits — so the one that waited
# goes first next time, and no role sharing a box starves another.
svc_order() {
  local r t
  for r in $SVC_ROLES; do
    t="$(stat -c %Y "$(svc_dir_of "$r")/service/wake.box" 2>/dev/null)" || t=0
    printf '%s %s\n' "${t:-0}" "$r"
  done | sort -s -n -k1,1 | awk '{print $2}' | paste -sd' ' -
}

# svc_write_lines FILE — stdin's lines into FILE, whole: a temp file beside it
# (the role's own, 0600), then one rename. Never appended in place.
svc_write_lines() {
  local tmp
  tmp="$(umask 077; mktemp "$1.XXXXXX")" || return 1
  if ! { cat >"$tmp" && mv -fT "$tmp" "$1"; }; then rm -f "$tmp"; return 1; fi
}

# How long after a wake ends its unanswered items wait for the floor to take
# its answers before the wake is counted failed (THE LEDGER, above).
SVC_SETTLE_GRACE_S="${CREW_SVC_SETTLE_GRACE_S:-60}"

# svc_ledger ROLE SD OPEN DRY — THE LEDGER's pass (see the header), under
# service/.failures.lock. OPEN: the open items' keys, a JSON array. Prints
# `handed <JSON array>` (the keys to leave out of this wake) on its last
# line, or `settling` while the last wake's answers may still be on their
# way (nothing is staged then); says before it what it settled. 1 when the
# lock cannot be had.
svc_ledger() {
  local role="$1" sd="$2" open="$3" dry="$4"
  ( flock -w 30 9 || exit 3
    local handed pruned rc missing n age c c0
    handed="[]"
    if [ -f "$sd/handed" ]; then
      handed="$(jq -cR -s 'split("\n") | map(select(length > 0))' "$sd/handed")" || exit 1
    fi
    pruned="$(jq -c --argjson open "$open" '[.[] | select(. as $k | $open | index([$k]))] | unique' <<<"$handed")" || exit 1
    if [ "$dry" -eq 0 ] && [ "$pruned" != "$(jq -c unique <<<"$handed")" ]; then
      jq -r '.[]' <<<"$pruned" | svc_write_lines "$sd/handed" || exit 1
    fi
    # The last wake, settled once it has ended: what it was handed that is
    # still open and was never answered.
    if [ -f "$sd/handing" ] && [ "$dry" -eq 0 ]; then
      rc="$(cat "$sd/last-wake.rc" 2>/dev/null)"
      c=0; read -r c0 _ 2>/dev/null <"$sd/wake.failures" && [[ "$c0" =~ ^[0-9]+$ ]] && c=$c0
      if [ -n "$rc" ]; then
        missing="$(jq -R -s --argjson open "$open" --argjson h "$pruned" '
          split("\n") | map(select(length > 0)) | map(select(. as $k | ($open | index([$k])) and ($h | index([$k]) | not)))' "$sd/handing")" || exit 1
        n="$(jq length <<<"$missing")"
        age=$(( $(date +%s) - $(stat -c %Y "$sd/last-wake.rc" 2>/dev/null || echo 0) ))
        if [ "$n" -eq 0 ]; then
          # Answered all it was handed: the wake did its work, whatever its
          # rc (an answer sent, then a crash on the way out): its count,
          # give-up and deadline cleared, and an rc not 0 said.
          [ "$rc" = 0 ] || [ "$c" -eq 0 ] || echo "  $role service: its last wake ended $rc but answered all it was handed — its failed wakes are cleared (its output: $sd/last-wake.log)"
          rm -f "$sd/wake.failures" "$sd/gave-up" "$sd/timed-out" "$sd/oom-killed" "$sd/interrupted"
        elif [ "$age" -lt "$SVC_SETTLE_GRACE_S" ]; then
          echo "  $role service: its last wake ended ${age}s ago with $n of what it was handed not yet answered — the floor may still be taking its answers; settled ${SVC_SETTLE_GRACE_S}s after it ended, nothing staged meanwhile"
          echo settling; exit 0
        elif [ -f "$sd/restarted" ]; then
          # A run a restart stopped, or could not reach: the operator's act,
          # never a failed wake (svc_restart). What it left waits no backoff.
          echo "  $role service: its last wake, stopped by a restart, left $n of what it was handed unanswered — not counted as a failed wake; they stay open and are staged again"
        elif [ "$rc" = 0 ]; then
          printf '%s %s\n' "$((c + 1))" "$(date +%s)" >"$sd/wake.failures"
          echo "  $role service: its last wake ended 0 but left $n of what it was handed unanswered — counted as a failed wake; they stay open and are staged again"
        fi
        # An rc not 0 with items unanswered: svc_settle counted it already.
      elif [ ! -f "$sd/restarted" ]; then
        # No run settled since it was handed (one never started): a failed wake.
        printf '%s %s\n' "$((c + 1))" "$(date +%s)" >"$sd/wake.failures"
      fi
      rm -f "$sd/handing" "$sd/restarted"
    fi
    echo "handed $pruned"
  ) 9>>"$sd/.failures.lock" 2>/dev/null
}

# svc_pass ROLE DRY — one host pass of the role's service (see the header).
# Silent while the switch is unset.
svc_pass() {
  local role="$1" dry="${2:-0}" dir box home sd items n digest boxes staged state why nums handing
  svc_role "$role" || return 0
  dir="$(svc_dir_of "$role")"
  box="$(svc_box "$role" "$dir")"
  [ -n "$box" ] || return 0
  home="$(fleet_repo_of "$dir")"
  # A chair fleet whose repository is not settled (#1014) is one the host
  # holds: its service is not woken for it either, or the two would fight.
  if [ -z "$home" ] || [ -n "$(fleet_repo_problem "$dir" "$dir/fleet.conf")" ]; then
    echo "  $role service: $(fleet_repo_missing "$dir") — not woken"; return 0
  fi
  sd="$(svc_state_dir "$dir")" || { echo "  $role service: cannot write $dir/service — not woken"; return 0; }
  local nounit
  nounit="$(svc_unit_why "$role" "$dir")"
  if [ -n "$nounit" ]; then
    # For Needs you too (service/no-unit): an operator who never read the
    # changelog sees what to run.
    [ "$dry" -eq 1 ] || printf '%s %s %s\n' "$(date +%s)" "$box" "$nounit" >"$sd/no-unit"
    echo "  $role service: NOT WOKEN — $nounit; the $role box answers meanwhile"; return 0
  fi
  [ "$dry" -eq 1 ] || rm -f "$sd/no-unit"
  # The last run: still going, or settled now (how it ended, recorded). A dry
  # run only looks.
  local src=0 wbox
  if [ "$dry" -eq 1 ]; then svc_awake "$sd" && src=2; else svc_settle "$role" "$sd" || src=$?; fi
  if [ "$src" -ne 0 ]; then
    # A watcher's wake from before #1040 records no run: it ran in the switch's box.
    read -r wbox _ 2>/dev/null <"$sd/wake.run" || wbox="$box"
    if [ "$src" -eq 3 ]; then echo "  $role service: awake in ${wbox:-$box} (its unit's state could not be read) — nothing staged while its wake runs"
    else echo "  $role service: awake in ${wbox:-$box} — nothing staged while its wake runs"; fi
    return 0
  fi
  svc_timed_out_line "$role" "$sd" "  $role service: "
  svc_oom_line "$role" "$sd" "  $role service: "
  svc_interrupted_line "$role" "$sd" "  $role service: "
  local other
  if other="$(svc_box_busy "$box" "$role")"; then
    echo "  $role service: the $other service's wake is running in $box (one wake a box) — woken once it ends"; return 0
  fi
  # Nothing it answers could land: said once, where a person looks, and
  # never counted against the wake (the wake is not what failed). A wake
  # that ran meanwhile is not settled either: what it answered could not
  # be posted.
  local blocked
  if declare -F "${role}svc_blocked" >/dev/null && blocked="$("${role}svc_blocked" "$home")"; then
    if [ "$dry" -eq 0 ]; then
      # Under the lock, and only while the switch is still set there (#1037):
      # a `service off` that cleared it meanwhile is never undone.
      ( flock -w 30 9 || exit 3
        [ -n "$(svc_box "$role" "$dir")" ] || exit 4
        rm -f "$sd/handing" "$sd/restarted"
        printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$blocked" | svc_write_lines "$sd/blocked"
      ) 9>>"$sd/.failures.lock" 2>/dev/null || true
    fi
    echo "  $role service: NOT WOKEN — $blocked; nothing is counted against its wakes"; return 0
  fi
  [ "$dry" -eq 1 ] || rm -f "$sd/blocked"
  ! declare -F "${role}svc_prime" >/dev/null || "${role}svc_prime" "$home"
  if ! items="$("${role}svc_items" "$home" "$sd")" || ! jq -e 'type == "array"' >/dev/null 2>&1 <<<"$items"; then
    echo "  $role service: $("${role}svc_unreadable" "$home") — nothing staged"; return 0
  fi
  if [ "$SVC_LEDGER" = 1 ]; then
    local led handedk
    if ! led="$(svc_ledger "$role" "$sd" "$(jq -c '[.[].key]' <<<"$items")" "$dry")"; then
      echo "  $role service: could not read its ledger under $sd/.failures.lock — nothing staged"; return 0
    fi
    grep -v '^handed \|^settling$' <<<"$led" || true
    [ "$(tail -1 <<<"$led")" != settling ] || return 0
    handedk="$(sed -n 's/^handed //p' <<<"$led" | tail -1)"
    items="$(jq -c --argjson h "${handedk:-[]}" --argjson max "${SVC_MAX:-0}" \
      '[.[] | select(.key as $k | $h | index([$k]) | not)] | if $max > 0 then .[:$max] else . end' <<<"$items")"
  fi
  n="$(jq length <<<"$items")"
  [ "$n" -gt 0 ] || { echo "  $role service: $("${role}svc_none" "$home")"; return 0; }
  nums="$(jq -r '[.[].label] | join(" ")' <<<"$items")"
  digest="$(jq -c '[.[].key] | sort' <<<"$items" | sha256sum | cut -c1-16)"
  # Without a ledger, the last wake's digest says what it answered; with
  # one, the ledger alone does (an exit 0 that answered nothing is a failed
  # wake, never "already handed").
  if [ "$SVC_LEDGER" != 1 ] && [ "$digest" = "$(cat "$sd/woken.digest" 2>/dev/null)" ]; then
    echo "  $role service: $nums already handed to its last wake — not woken again until one moves"; return 0
  fi
  local backoff
  backoff="$(svc_backoff "$role" "$sd")"
  case "$backoff" in
    gave-up*)
      # Said where a person looks: Needs you lists this file (floor/queue.py).
      # Written under the lock, and only if it still holds there: a retry
      # (Needs you's Dismiss) that cleared the count meanwhile wins.
      local lrc=0
      ( flock -w 30 9 || exit 3
        case "$(svc_backoff "$role" "$sd")" in
          gave-up*) [ -e "$sd/gave-up" ] || printf '%s %s\n' "${backoff#gave-up }" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" >"$sd/gave-up" ;;
          *) exit 4 ;;
        esac ) 9>>"$sd/.failures.lock" 2>/dev/null || lrc=$?
      case "$lrc" in
        0) ;;
        4) echo "  $role service: its failed wakes were cleared meanwhile (crew $role service retry) — woken on the next tick"; return 0 ;;
        *) echo "  $role service: could not take $sd/.failures.lock (not writable, or held over 30s) — the give-up is not recorded for Needs you this tick" ;;
      esac
      echo "  $role service: GAVE UP after ${backoff#gave-up } failed wakes in a row — NO $SVC_UPPER ANSWERS $nums until a person clears it: crew $role service retry (its output: $sd/last-wake.log)"; return 0 ;;
    wait*) echo "  $role service: its last wake failed ($(svc_failures "$sd" | cut -d' ' -f1) in a row) — $nums wait; backing off until $(date -u -d "@${backoff#wait }" +%H:%MZ)"; return 0 ;;
  esac
  if [ "$dry" -eq 1 ]; then echo "  $role service: would stage $nums and wake it in $box"; return 0; fi
  # The box is the service's: started like any member when it is down, so a
  # box that died is up again on the next pass — once it is known to be the
  # box crew minted. The name is not the box: one removed and made again
  # under it (by hand) is neither started, nor sent the login, nor woken.
  state="$(box_state "$box")"
  if [ "$state" = stopped ] || [ "$state" = running ]; then
    if ! svc_minted "$box"; then
      echo "  $role service: $box is not the box crew minted for the service (made again under its name, or its identity unreadable) — not woken; crew $role init --service --box <new-name> mints one"; return 0
    fi
  fi
  if [ "$state" = stopped ]; then
    if ! box start "$box" </dev/null >/dev/null 2>&1 || ! tick_box_ready "$box" "${HOST_TICK_READY_S:-120}"; then
      echo "  $role service: $box is stopped and did not start — not woken"; return 0
    fi
    state=running
  fi
  [ "$state" = running ] || { echo "  $role service: $box is $state — not woken"; return 0; }
  why="$(svc_credential "$role" "$dir" "$box")" || { echo "  $role service: $why — not woken"; return 0; }
  boxes="$(svc_boxes)"
  SVC_WAKE_ID="$(date -u +%Y%m%dT%H%M%SZ)-$RANDOM$RANDOM"
  staged="$("${role}svc_staged" "$home" "${boxes:-[]}" <<<"$items")"
  # The host's own copy first: a message from this wake is checked against it.
  ( umask 077; printf '%s\n' "$staged" >"$sd/$role-staged.json.tmp" && mv -f "$sd/$role-staged.json.tmp" "$sd/$role-staged.json" ) \
    || { echo "  $role service: cannot write the host's copy of the staging — not woken"; return 0; }
  if ! printf '%s\n' "$staged" | svc_root "$box" stage "$role" "$SVC_FLEET" "$SVC_STAGE" >/dev/null 2>&1; then
    echo "  $role service: staging into $box failed (crew $role init --service installs its tree) — not woken"; return 0
  fi
  # The unit, readied for this run (crew-service-root.sh unit): its limits,
  # its deadline and the wake's own args in the instance's drop-ins. A box
  # whose unit is not this tree's (rc 4), or whose tree has no such step (an
  # older one: rc 2), is one init has not set up since #1040: its record goes,
  # so the role's box answers from the next tick until init is re-run. A
  # value it refused (rc 3) is said, and nothing else changes. It says the
  # box's boot, kept with the run: a run whose box restarted never ended on
  # its own (svc_settle).
  svc_wake_max "$role"
  svc_limits "$role" "$dir"
  SVC_WAKE_EXTRA=(); SVC_WAKE_NOTE=""; SVC_WAKE_TIMEOUT=""
  "${role}svc_wake_extra"
  # A role's longer wake (the planner's plan, #1042): the unit's deadline
  # outlasts its own timeout, its KILL grace and a margin, as for the 900s.
  if [[ "${SVC_WAKE_TIMEOUT:-}" =~ ^[1-9][0-9]{0,4}$ ]] && [ "$SVC_WAKE_MAX_S" -lt $((SVC_WAKE_TIMEOUT + SVC_WAKE_MIN_S - 900)) ]; then
    SVC_WAKE_MAX_S=$((SVC_WAKE_TIMEOUT + SVC_WAKE_MIN_S - 900))
  fi
  local urc=0 uout
  uout="$(svc_root "$box" unit "$role" "$SVC_FLEET" "$SVC_LIM_MEMORY_HIGH" "$SVC_LIM_MEMORY_MAX" "$SVC_LIM_CPU_WEIGHT" \
    "$SVC_WAKE_MAX_S" ${SVC_WAKE_EXTRA[@]+"${SVC_WAKE_EXTRA[@]}"} </dev/null 2>&1)" || urc=$?
  case "$urc" in
    0) ;;
    2|4) rm -f "$sd/unit.$box"
         echo "  $role service: NOT WOKEN — $box has no crew-svc@.service of this tree's ($(tail -1 <<<"$uout" | cut -c1-200)); re-run: crew $role init --service — the $role box answers meanwhile"; return 0 ;;
    *) echo "  $role service: its unit could not be readied in $box (rc $urc: $(tail -1 <<<"$uout" | cut -c1-200)) — not woken"; return 0 ;;
  esac
  # The ledger: what this wake is handed, settled by the next pass against
  # what the floor accepted. Written whole, and checked: a wake whose handing
  # is not on record is not woken. last-wake.rc goes first, so the settling
  # never reads an earlier wake's.
  if [ "$SVC_LEDGER" = 1 ]; then
    handing="$(jq -r '.[].key' <<<"$items")"
    if ! { rm -f "$sd/last-wake.rc" && printf '%s\n' "$handing" | svc_write_lines "$sd/handing"; }; then
      echo "  $role service: cannot write $sd/handing — not woken"; return 0
    fi
  fi
  if [ "${SVC_HISTORY:-0}" -gt 0 ]; then
    # This wake's copy, kept beside the last SVC_HISTORY: a message that lands
    # (or is retried, or recovered at a floor restart) after the next wake
    # is still checked against what its own wake was handed. Kept, and the
    # oldest pruned, only once the wake is staged and its handing on record:
    # a pass that wakes nothing never pushes a wake that ran out of the window.
    if ! ( umask 077; mkdir -p "$sd/staged.d" && printf '%s\n' "$staged" | svc_write_lines "$sd/staged.d/$SVC_WAKE_ID.json" ); then
      # Not woken: its handing comes off the record, so the next pass never
      # settles a wake that never ran as a failed one.
      rm -f "$sd/handing" "$sd/restarted"
      echo "  $role service: cannot keep this wake's copy of the staging — not woken"; return 0
    fi
    find "$sd/staged.d" -maxdepth 1 -name '*.json' -printf '%f\n' | sort | head -n "-$SVC_HISTORY" \
      | while read -r f; do rm -f "$sd/staged.d/$f"; done
  fi
  # The run: started in the box's systemd and left there (--no-block), nothing
  # of it the tick's. Recorded before the tick goes on, so the next pass —
  # however soon — reads it (svc_settle). A start systemd refused ran nothing
  # and is a failed wake, counted as any other.
  local unit sout boot
  unit="$(svc_unit "$role")"
  boot="$(sed -n 's/.* boot=\([0-9a-f-]*\)$/\1/p' <<<"$uout" | tail -1)"
  if ! sout="$(svc_systemctl "$box" start --no-block "$unit" 2>&1)"; then
    rm -f "$sd/handing" "$sd/restarted"
    { flock -w 30 9 || true
      local n=0 c
      read -r c _ 2>/dev/null <"$sd/wake.failures" && [[ "$c" =~ ^[0-9]+$ ]] && n=$c
      printf '%s %s\n' "$((n + 1))" "$(date +%s)" >"$sd/wake.failures"
    } 9>>"$sd/.failures.lock"
    echo "  $role service: $unit did not start in $box ($(tail -1 <<<"$sout" | cut -c1-200)) — counted as a failed wake"; return 0
  fi
  printf '%s %s %s %s %s %s %s\n' "$box" "$unit" "$SVC_WAKE_MAX_S" "$(date +%s)" "$digest" "$SVC_LIM_MEMORY_MAX" "$boot" >"$sd/wake.run"
  # The box it runs in, whatever the switch says later (svc_box_busy); its
  # mtime is when the role last woke (svc_order).
  printf '%s\n' "$box" >"$sd/wake.box"
  echo "  $role service: staged $nums and woke it in $box as $SVC_USER${SVC_WAKE_NOTE:+ ($SVC_WAKE_NOTE)}${why:+; $why}"
}

# svc_standdown ROLE NAME DRY — the role's box while the switch is set:
# never woken, and stopped. Run as the role's chair fleet (CONFIG_DIR is its
# definition). A running box is first staged its fleet definition — the
# switch in it, so its own duty stands down should anything start it again —
# then drained to the store and stopped once no duty holds its lock. Says
# what it did; 0 when the box is down (or absent), 2 while it finishes a run,
# 1 when it could not be stopped.
svc_standdown() {
  local role="$1" name="$2" dry="${3:-0}" st pstate
  st="$(box_state "$name")"
  case "$st" in
    running) ;;
    stopped) echo "$name: the $role runs as a service — its box is stopped"; return 0 ;;
    "?") echo "$name: the $role runs as a service — it has no box"; return 0 ;;
    *) echo "$name: the $role runs as a service — its box is $st, left alone"; return 1 ;;
  esac
  if [ "$dry" -eq 1 ]; then echo "$name: the $role runs as a service — its box is up, and would be drained and stopped"; return 0; fi
  stage_fleet_definition "$name" >/dev/null 2>&1 \
    || echo "$name: its fleet definition (the switch) could not be staged — stopping it all the same"
  read -r pstate _ <<<"$(drain_probe "$name")"
  if [ "$pstate" != idle ]; then
    echo "$name: the $role runs as a service — its box is finishing a run ($pstate); stopped once it is idle"; return 2
  fi
  if ! ( CREW_DRAIN_HOLD=1 cmd_drain "$name" ) >/dev/null 2>&1; then
    echo "$name: the $role runs as a service — drain failed; not stopping a box whose evidence the store does not hold"; return 1
  fi
  if ! box down "$name" </dev/null >/dev/null 2>&1; then
    drain_hold_release "$name"; echo "$name: the $role runs as a service — stop FAILED"; return 1
  fi
  sleep_note_stop "$name" 1
  sched_awake_drop "$name"
  echo "$name: the $role runs as a service — its box was drained to the store and stopped"
}

# svc_fleet_box BOX — the fleet whose roster lists BOX, any fleet's (a
# chair's included), or nothing.
svc_fleet_box() {
  local r
  for r in "$(fleets_dir)"/*/fleet.roster; do
    [ -f "$r" ] || continue
    if awk -v b="$1" '!/^[[:space:]]*(#|$)/ && $1 == b {f=1} END {exit !f}' "$r"; then basename "$(dirname "$r")"; return 0; fi
  done
  return 1
}

# svc_box_identity BOX — the box's identity, its creation time (`box info
# --json`'s created_at), or nothing when it cannot be read.
svc_box_identity() {
  box info "$1" --json 2>/dev/null </dev/null \
    | jq -r '(if type == "array" then .[0] else . end) | .created_at // empty | strings' 2>/dev/null | head -1
}

# svc_mint_record SD BOX ID — BOX recorded as minted for this role, with ID.
svc_mint_record() {
  grep -qx -- "$2" "$1/minted" 2>/dev/null || printf '%s\n' "$2" >>"$1/minted"
  printf '%s\n' "$3" | svc_write_lines "$1/minted.$2.id"
}

# svc_mint_forget SD BOX — BOX's record gone from this role's.
svc_mint_forget() {
  [ -f "$1/minted" ] || return 0
  grep -vx -- "$2" "$1/minted" | svc_write_lines "$1/minted"
  rm -f "$1/minted.$2.id"
}

# svc_id_norm ID — an identity (a created_at) as epoch seconds when it reads
# as a time (so `…:00Z` and `…:00.000Z` are one), else as written.
svc_id_norm() {
  local e
  if e="$(date -u -d "$1" +%s 2>/dev/null)"; then printf '%s\n' "$e"; else printf '%s\n' "$1"; fi
}

# svc_minted BOX — crew minted BOX for a service: any role's record (one host
# box serves the host's chairs, so the roles share this trust), and only while
# the box is the one recorded (its identity, compared as a time). A record of
# another identity is refused and KEPT: one misread (a format change, a box
# CLI that answered oddly) never forgets a box for good; a box that is gone is
# pruned by svc_minted_prune, from the box list. A record with no identity
# (made before they were kept) is trusted once and takes the box's.
svc_minted() {
  local r sd id want
  id="$(svc_box_identity "$1")"
  [ -n "$id" ] || return 1
  for r in $SVC_ROLES; do
    sd="$(svc_dir_of "$r")/service"
    grep -qx -- "$1" "$sd/minted" 2>/dev/null || continue
    if [ ! -f "$sd/minted.$1.id" ]; then
      printf '%s\n' "$id" | svc_write_lines "$sd/minted.$1.id" && return 0
      continue
    fi
    want="$(cat "$sd/minted.$1.id" 2>/dev/null)"
    [ "$(svc_id_norm "$want")" = "$(svc_id_norm "$id")" ] && return 0
  done
  return 1
}

# svc_minted_prune — every role's records of boxes that are gone, by a box
# list that could be read (none read: nothing pruned).
svc_minted_prune() {
  local list r sd b
  list="$(box list --json </dev/null 2>/dev/null)" && jq -e 'type == "array"' >/dev/null 2>&1 <<<"$list" || return 0
  for r in $SVC_ROLES; do
    sd="$(svc_dir_of "$r")/service"
    [ -f "$sd/minted" ] || continue
    while read -r b; do
      [ -n "$b" ] || continue
      jq -e --arg b "$b" 'any(.[]; .name == $b)' >/dev/null <<<"$list" || svc_mint_forget "$sd" "$b"
    done < <(cat "$sd/minted")
  done
}

# --- the operator's steps -------------------------------------------------------

# svc_init ROLE DIR BOX — `crew <role> init --service`: the box (minted when
# absent), the tree and the CLI in it, the user and folder, the login, and
# only then the switch.
svc_init() {
  local role="$1" dir="$2" box="$3" name agent state out why
  svc_role "$role" || die "the $role does not run as a service"
  read -r name agent <<<"$(svc_member "$dir")"
  [ -n "$name" ] || die "the $role has no member (crew $role init first)"
  [[ "$box" =~ $SVC_BOX_RE ]] || usage_error "--box takes a box name, not '$box'"
  local of sd
  if of="$(svc_fleet_box "$box")"; then
    [ "$of" != "$role" ] || die "$box is the $role's own box; the service runs in another (the host box), and this one is retired"
    die "$box is a member of fleet $of; the service runs in a box of its own, minted by crew for it"
  fi
  sd="$(svc_state_dir "$dir")" || die "cannot write $dir/service"
  svc_minted_prune
  # shellcheck disable=SC1090
  ( . "$CREW_ROOT/shared/conf/agents/$agent.conf" 2>/dev/null; declare -F bot_cli_service_cmd >/dev/null && bot_cli_service_cmd /dev/null x "" >/dev/null 2>&1 ) \
    || die "the $role runs on $agent, and $agent has no verified way to run with only an MCP server's tools — only claude does today"
  svc_cred_kind "$agent" >/dev/null || die "the $agent profile names no login that travels in the environment"
  local blocked
  if declare -F "${role}svc_blocked" >/dev/null && blocked="$("${role}svc_blocked" "$(fleet_repo_of "$dir")")"; then
    die "the service would answer nothing: $blocked — nothing set up; re-run crew $role init --service once it can"
  fi
  [ "$(box_entry_mode)" = user ] || die "a service needs box 0.11.0 or later (box exec --user) — upgrade box first"
  state="$(box_state "$box")"
  if [ "$state" = "?" ]; then
    if ! out="$(box list --json </dev/null 2>/dev/null)" || ! jq -e 'type == "array"' >/dev/null 2>&1 <<<"$out"; then
      die "cannot tell whether $box exists (box list --json failed) — nothing made"
    fi
    jq -e --arg b "$box" 'any(.[]; .name == $b)' >/dev/null <<<"$out" && die "$box exists but its state cannot be read — nothing changed"
    echo "$role: minting $box for the service ($agent tenant, 2 CPU, 4GiB memory, 20GiB disk)"
    box_mint_fresh "$box" "$agent" 2 4GiB 20GiB || die "could not mint $box"
    local mid
    mid="$(svc_box_identity "$box")"
    [ -n "$mid" ] || die "$box was minted, but its identity (box info's created_at) cannot be read — re-run crew $role init --service"
    svc_mint_record "$sd" "$box" "$mid" || die "could not record $box as minted in $sd"
    state="$(box_state "$box")"
  elif ! svc_minted "$box"; then
    # Root runs crew's install in it, and the service's login lives there:
    # only a box crew made for this, never one somebody else holds.
    die "$box was not minted by crew for the service — name a box that does not exist yet (crew mints it), or crew $role init --service --box <new-name>"
  elif ! grep -qx -- "$box" "$sd/minted" 2>/dev/null || [ ! -f "$sd/minted.$box.id" ]; then
    # Minted for another of the host's services: this one shares it, and
    # keeps the identity it was checked against.
    svc_mint_record "$sd" "$box" "$(svc_box_identity "$box")" || die "could not record $box as minted in $sd"
  fi
  if [ "$state" = stopped ]; then box start "$box" </dev/null >/dev/null || die "could not start $box"; state=running; fi
  [ "$state" = running ] || die "$box is $state — start it, then re-run"
  # The tree is every role's: never swapped while a wake of any role runs
  # from it. Under the host maintenance lock (the tick that starts wakes
  # takes it), so none starts during the install either.
  local lk busy
  mkdir -p "$HOST_STATE_DIR" 2>/dev/null
  exec {lk}>>"$HOST_JOB_LOCK" || die "cannot open the host maintenance lock at $HOST_JOB_LOCK"
  flock -w "${CREW_SVC_INIT_LOCK_WAIT_S:-120}" "$lk" || die "the host maintenance lock is held (a tick or another job) — nothing installed; re-run crew $role init --service"
  # The role's own wake, whatever the switch says (`service off` during a
  # wake leaves it running, in whatever box): its ledger is never cleared,
  # nor its folder reinstalled, under it.
  if svc_awake "$sd"; then
    die "the $role service's wake is still running (in $(cat "$sd/wake.box" 2>/dev/null || echo its box)) — nothing installed, nothing cleared; re-run once it ends (crew $role service says)"
  fi
  if busy="$(svc_box_busy "$box")"; then
    die "the $busy service's wake is running in $box, from the tree this would replace — nothing installed; re-run once it ends (crew $busy service says)"
  fi
  echo "$role: installing crew's files at $SVC_TREE in $box, root's (and $agent at /usr/local/bin)"
  out="$(svc_install_script "$role" "$agent" "$(svc_payload)" | box root "$box" 2>&1)" || true
  exec {lk}>&-
  if ! grep -q '^crew-install: ok ' <<<"$out"; then
    rm -f "$sd/unit.$box"
    die "the install in $box failed: $( { grep -E '^(crew-install|crew-service-root):' <<<"$out" || echo "no word from it"; } | tail -1 | cut -c1-300)"
  fi
  grep '^crew-install: ' <<<"$out" | sed "s/^crew-install: /$role: /"
  # The unit is in the box (#1040): recorded, so the tick wakes it as one. A
  # run recorded before is over (no wake runs: checked above under the lock).
  ( umask 077; printf '%s\n' "$(sed -n 's/^crew-install: ok \([^ ]*\).*/\1/p' <<<"$out" | tail -1)" >"$sd/unit.$box" ) \
    || die "could not record the unit in $sd/unit.$box"
  rm -f "$sd/wake.run"
  # The folder may be new (a box minted again): the login is sent, not assumed.
  rm -f "$sd/credential.$box.digest"
  # A person set it up again: what failed before is tried afresh.
  svc_clear_failures "$role" "$sd"
  if why="$(svc_credential "$role" "$dir" "$box")"; then
    echo "$role: the service's login: ${why:-already current}"
  elif [ "$(box_state "$name")" != "?" ] && [ -z "$(svc_box "$role" "$dir")" ]; then
    # The role's box answers today: the switch would turn it off for a
    # service that cannot run. Nothing is switched until the service can.
    die "the service has no usable login — $why. The $role box keeps answering; assign an oauth-token login ($agent setup-token, then crew --fleet $role creds add agent <entry> $agent and crew --fleet $role creds assign $name agent:<entry>), then re-run crew $role init --service"
  else
    echo "$role: the service has no login yet — $why; the tick sends it once assigned"
  fi
  svc_switch_write "$role" "$dir" "$box" || die "$(fleetconf_failed $? "could not set $SVC_KEY in $dir/fleet.conf (said above)")"
  echo "$role: $SVC_KEY=$box — the $role now runs as a service in $box; its box is no longer woken"
  # One answers: the role's own box is staged the switch and stopped.
  local m _r
  while read -r m _r; do
    [ -n "$m" ] || continue
    svc_standdown "$role" "$m" 0 | sed "s/^/$role: /" || true   # said; the tick finishes a box still in a run
  done < <(grep -vE '^[[:space:]]*(#|$)' "$dir/fleet.roster" 2>/dev/null)
  echo "next: restart the floor (systemctl restart crew-floor.service) — the $role fleet's floor reads the switch at its start, and only then collects the service's $SVC_OUT; crew $role retire records the $role box retired"
}

# svc_retire ROLE DIR — `crew <role> retire`, run as the role's chair fleet
# (CONFIG_DIR is DIR): drain each of its boxes to the store and stop it.
# Refused unless the switch is set. Nothing is removed: the roster, the store
# and the box stay, and `crew <role> service off` brings the box path back on
# the next tick.
svc_retire() {
  local role="$1" dir="$2" box name _rest rc=0
  svc_role "$role" || die "the $role does not run as a service"
  box="$(svc_box "$role" "$dir")"
  [ -n "$box" ] || die "the $role does not run as a service ($SVC_KEY is unset) — retiring its box would leave no $role; crew $role init --service first"
  local nounit
  nounit="$(svc_unit_why "$role" "$dir")"
  [ -z "$nounit" ] || die "the service cannot be woken, so retiring its box would leave no $role: $nounit"
  while read -r name _rest; do
    [ -n "$name" ] || continue
    # The caller runs as the role's chair fleet (cli/crew re-executes so):
    # cmd_drain drains into its store.
    svc_standdown "$role" "$name" 0 | sed "s/^/$role: /" || rc=1
  done < <(grep -vE '^[[:space:]]*(#|$)' "$dir/fleet.roster" 2>/dev/null)
  if [ "$rc" -ne 0 ]; then
    echo "$role: NOT retired — a $role box is still up (above); the service in $box answers meanwhile, and the tick stops the box once it can. Re-run crew $role retire"
    return 1
  fi
  ( umask 077; date -u +%Y-%m-%dT%H:%M:%SZ >"$(svc_state_dir "$dir")/box-retired" ) || true
  # shellcheck disable=SC2153  # SVC_ONE is the role's descriptor's
  echo "$role: retired — the service in $box answers $SVC_IN. The way back: crew $role service off (the box is started on the next $SVC_ONE)"
}

# svc_status ROLE DIR — `crew <role> service`.
svc_status() {
  local role="$1" dir="$2" box sd
  svc_role "$role" || return 0
  box="$(svc_box "$role" "$dir")"
  if [ -z "$box" ]; then echo "$role service: off — the $role box answers $SVC_IN (crew $role init --service turns it on)"; return 0; fi
  sd="$(svc_state_dir "$dir")"
  echo "$role service: on, in $box ($SVC_KEY)"
  echo "  user: $SVC_USER · tree: $SVC_TREE · staged: $(jq -r "$SVC_LIST_JQ" "$sd/$role-staged.json" 2>/dev/null || echo nothing)"
  local nounit
  nounit="$(svc_unit_why "$role" "$dir")"
  if [ -z "$nounit" ] && svc_awake "$sd"; then echo "  awake now ($(svc_unit "$role"))"
  elif [ -f "$sd/wake.run" ]; then echo "  asleep; its last wake ended, and the next tick records how"
  else echo "  asleep; last wake: $(tail -1 "$sd/last-wake.log" 2>/dev/null || echo none)$([ ! -s "$sd/last-wake.rc" ] || echo " (rc $(cat "$sd/last-wake.rc"))")"; fi
  [ ! -f "$sd/box-retired" ] || echo "  the $role box was retired $(cat "$sd/box-retired")"
  svc_timed_out_line "$role" "$sd" "  "
  svc_oom_line "$role" "$sd" "  "
  svc_interrupted_line "$role" "$sd" "  "
  # Nothing it answers could land (<role>svc_blocked): said, and why.
  local blocked
  if declare -F "${role}svc_blocked" >/dev/null && blocked="$("${role}svc_blocked" "$(fleet_repo_of "$dir")")"; then
    echo "  BLOCKED: $blocked — nothing is woken, and nothing counted, until it can"
  fi
  # Failed wakes in a row (only a wake that ends 0, or a person, clears them).
  local c at n waits
  read -r c at <<<"$(svc_failures "$sd")"
  if [ "$c" -gt 0 ]; then
    read -r -a waits <<<"$(svc_backoff_waits "$role")"
    n="${#waits[@]}"
    if [ "$c" -gt "$n" ]; then
      echo "  WAKES FAILING: $c in a row — GAVE UP; no $role answers until crew $role service retry (the wake's output: $sd/last-wake.log)"
    else
      echo "  wakes failing: $c in a row — next try after $(date -u -d "@$((at + waits[c - 1]))" +%Y-%m-%dT%H:%MZ); gives up after $n (crew $role service retry tries at once)"
    fi
  fi
  [ -z "$nounit" ] || echo "  NOT WOKEN: $nounit; the $role box answers meanwhile"
}

# svc_retry ROLE DIR — `crew <role> service retry`: the failed wakes and a
# give-up cleared, so the next pass wakes the service at once.
svc_retry() {
  local role="$1" sd
  svc_role "$role" || die "the $role does not run as a service"
  sd="$(svc_state_dir "$2")" || die "cannot write $2/service"
  svc_clear_failures "$role" "$sd"
  [ -n "$(svc_box "$role" "$2")" ] || { echo "$role service: off — nothing to retry (crew $role init --service turns it on)"; return 0; }
  echo "$role service: failed wakes cleared — the next tick wakes it on the $SVC_IN that wait"
}

# svc_restart ROLE DIR — `crew <role> service restart`: a wake in flight is
# stopped (its unit, in the box it runs in), and every recorded wake
# (service/wake.run) is settled — one that ended in its box but no tick has
# settled yet too — then its failed wakes and a give-up are cleared, as
# `retry` clears them, and its ledger: the next tick stages every open item
# afresh and wakes it. But when the last wake ended (or was just stopped,
# or just settled) within SVC_SETTLE_GRACE_S, or could not be settled, its
# answers may still be on their way to the floor: the ledger is kept, so the
# tick settles that wake first (THE LEDGER) and stages only what it left
# unanswered — never a second plan for one already written. Under the host
# maintenance lock, so no tick starts a wake meanwhile. The switch off,
# nothing is done.
svc_restart() {
  local role="$1" dir="$2" sd wbox unit _max at _r lk keep="" age=""
  svc_role "$role" || die "the $role does not run as a service"
  [ -n "$(svc_box "$role" "$dir")" ] || { echo "$role service: off — nothing to restart (crew $role init --service turns it on)"; return 0; }
  sd="$(svc_state_dir "$dir")" || die "cannot write $dir/service"
  mkdir -p "$HOST_STATE_DIR" 2>/dev/null
  exec {lk}>>"$HOST_JOB_LOCK" || die "cannot open the host maintenance lock at $HOST_JOB_LOCK"
  flock -w "${CREW_SVC_INIT_LOCK_WAIT_S:-120}" "$lk" || die "the host maintenance lock is held (a tick or another job) — nothing restarted; run it again"
  if [ -f "$sd/wake.run" ] && read -r wbox unit _r 2>/dev/null <"$sd/wake.run"; then
    if svc_awake "$sd"; then
      echo "$role service: stopping its wake in $wbox ($unit)"
      if ! svc_systemctl "$wbox" stop "$unit" >/dev/null 2>&1; then
        exec {lk}>&-; die "could not stop $unit in $wbox — nothing cleared; run it again"
      fi
    fi
    # Settled whether it was stopped here or ended on its own: last-wake.rc
    # is then this wake's, and its age below is how long ago it ended.
    svc_settle "$role" "$sd" >/dev/null || true
  fi
  if [ "$SVC_LEDGER" = 1 ] && [ -f "$sd/handing" ]; then
    if [ -f "$sd/wake.run" ]; then
      # Not settled (its box did not answer): its end is unknown, so its
      # answers may yet arrive.
      keep="keep-ledger"
    elif [ -f "$sd/last-wake.rc" ]; then
      age=$(( $(date +%s) - $(stat -c %Y "$sd/last-wake.rc" 2>/dev/null || echo 0) ))
      [ "$age" -ge "$SVC_SETTLE_GRACE_S" ] || keep="keep-ledger"
    fi
  fi
  svc_clear_failures "$role" "$sd" $keep || { exec {lk}>&-; return 1; }
  # A run it could not settle is the operator's to have stopped: when a tick
  # settles it, it is not counted a failed wake (no backoff after a restart).
  if [ -n "$keep" ] && [ -z "$age" ]; then
    { read -r wbox unit _max at _r <"$sd/wake.run" && printf '%s %s %s %s\n' "$(date +%s)" "$wbox" "$unit" "$at" >"$sd/restarted"; } 2>/dev/null || true
  fi
  exec {lk}>&-
  if [ -n "$keep" ] && [ -z "$age" ]; then
    echo "$role service: restarted — its failed wakes are cleared; its last wake could not be settled (its box did not answer), so its ledger is kept: the next tick settles it first (never counted as a failed wake) and stages only what it left unanswered"
  elif [ -n "$keep" ]; then
    echo "$role service: restarted — its failed wakes are cleared; its last wake ended ${age}s ago, so its ledger is kept until the floor has taken its answers (${SVC_SETTLE_GRACE_S}s): the next tick after that stages what it left unanswered and wakes it"
  else
    echo "$role service: restarted — its failed wakes and its ledger are cleared; the next tick stages what waits afresh and wakes it"
  fi
}

# svc_off ROLE DIR — `crew <role> service off`: the switch unset.
svc_off() {
  local role="$1" dir="$2"
  svc_role "$role" || return 0
  [ -n "$(svc_box "$role" "$dir")" ] || { echo "$role service: already off"; return 0; }
  svc_switch_write "$role" "$dir" || die "$(fleetconf_failed $? "could not unset $SVC_KEY in $dir/fleet.conf (said above)")"
  rm -f "$(svc_state_dir "$dir")/box-retired"
  svc_clear_failures "$role" "$(svc_state_dir "$dir")"
  echo "$role service: off — the $role box answers $SVC_IN again from the next tick (started on the next one if it is stopped)"
  echo "  the service's box, its tree and its user stay; crew $role init --service turns it back on"
  echo "  restart the floor (systemctl restart crew-floor.service) so the $role fleet's floor stops collecting the service"
}
