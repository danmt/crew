# cli/lib/help.sh — the command table (CMDS: the one place a verb is
# declared), the verb lookup and the help text.
# Sourced by cli/crew; no module runs on its own (#1058).
# shellcheck shell=bash


# ---------------------------------------------------------------------------
# The command table.
#
#   verb ^ synopsis ^ one-line summary ^ function
#
# It is the single source of truth for what exists, what it looks like, what
# the help says, and what runs. The help cannot drift from the code because it
# is rendered from the rows that dispatch. Before this, the command list lived
# THREE times — the header comment printed as help, a hand-written dispatch
# `case`, and each verb's own usage string — and they had already diverged:
# the header advertised `crew hire <box> [--force]` while the verb had grown
# --role, --agent and --ref.
#
# Fields are ^-separated because a synopsis contains '|' and '[]' freely.
#
# crew's table is four fields, not box's seven: every crew verb is a shell
# function with its own argument parsing, so there is no precondition engine
# or thin-wrapper action to encode. Copying box's shape here would have been
# five empty columns.
CMDS=(
  "new^<roster-name> | --role <r> --agent <a> [--name <n>] [--from <box>[/<snap>]] [--force]^Create one box — infrastructure only; it does nothing until hired^cmd_new"
  "create-all^^Create every roster box that does not exist yet^cmd_create_all"
  "hire^<box> [--role <r> --agent <a>] [--ref <version-or-git-ref>] [--pool <p>] [--force] [--allow-offroster]^Put a box on duty: engine installed, cron armed. Idempotent^cmd_hire"
  "hire-all^[--ref <version-or-git-ref>]^Hire every created roster box; skips those already at this version^cmd_hire_all"
  "up^[<box>] [--dry-run]^Converge the fleet (or one member): create missing, start stopped, hire, report^cmd_up"
  "restart^<box>... | --all [--force-after <hours>]^Drain and cycle selected boxes; busy boxes are skipped^cmd_restart"
  "resize^<box> [--size s|m|l|xl|default] [--cpu <n>] [--memory <size>] [--disk <size>] [--restart [--force-after <hours>]] [--force] [--dry-run]^Change a member's box size: its roster line, applied stopped or at a graceful restart^cmd_resize"
  "host^[--json]^The host's CPUs, memory and pool beside what every box is allotted^cmd_host"
  "disk^[--json] | trim <box>... | trim --all | release | gate <box> [<what>]^The storage pool against its warn and critical marks, each box's disk, snapshots and last trim, and the gap no instance accounts for; trim a guest now^cmd_disk"
  "operator^list | add <name> [--generate] | rm <name>^The floor's logins, one per person: the password on stdin, stored hashed, never read back^cmd_operator"
  "planner^[init [--repo <owner/repo>] [--agent <a>] [--name <n>] [--size s|m|l|xl] [--login <gh-login>] [--service [--box <b>]] | service [off|retry|restart] | retire | request <text> | autonomy [<class> propose|direct]]^The host's planner of fleets: make its reserved fleet and member, or say where it stands; run it as a service in a host box with its records in the host store (#1042); ask it something; set what it may do without you^cmd_planner"
  "sentinel^[--json] | init [--repo <owner/repo>] [--agent <a>] [--name <n>] [--size s|m|l|xl] [--service [--box <b>]] | service [off|retry|restart] | retire^The sentinel: its instruments' open findings, or make the chair that diagnoses them; it never acts; or run it as a service in a host box (#994)^cmd_sentinel"
  "mechanic^[init [--repo <owner/repo>] [--agent <a>] [--name <n>] [--size s|m|l|xl] [--service [--box <b>]] | service [off|retry|restart] | retire]^The mechanic: make the chair that turns a diagnosis into one named remedy, run by the host once approved; or run it as a service in a host box (#994)^cmd_mechanic"
  "policy^[--json] | set <KEY=VALUE>...^The host's policy: the memory budget and reserve, CPU ratio, shares per fleet, the planner box's autonomy (PLANNER_AUTONOMY; a planner service's is per class: crew planner autonomy)^cmd_policy"
  "config^get <fleet> [<KEY>] [--json] | set <fleet> <KEY=VALUE>... [--dry-run] [--json] | unset <fleet> <KEY>... [--dry-run] [--json] | alert <fleet> [--host-only] [--json]^A fleet's settings: each key's effective value and whether it is the default or set here; set or unset the console-writable ones in its fleet.conf, sleep.<member> on its roster line; where its alerts go now^cmd_config"
  "pressure^[--json] [--hours <n>]^How much the host's limits slow the work: waits by cause, time to wake, memory against the budget, each login's headroom^cmd_pressure"
  "flow^[--json] [--refresh]^Work through the fleets' repositories in 7 days: merged PRs, lead time from ready, review rounds, CI wait, cost per merged PR^cmd_flow"
  "down^[--force]^Drain and stop every roster box; --force skips the drain^cmd_down"
  "reset^[--cut] <box>... | --all [--force-after <hours>]^Restore boxes to their 'armed' checkpoint; --cut takes that checkpoint^cmd_reset"
  "status^[<box>]^Engine version and duty evidence, per box^cmd_status"
  "tick^[--dry-run]^The host tick: read each board once, start a box only for work its member owns, stop an idle one^cmd_tick"
  "maintain^[--dry-run]^The boards the engine keeps: each driver=crew repository's pinned ceremony-maintain, within a deadline, on its own timer^cmd_maintain"
  "stop^<box> [--force]^Hold a member off, keeping its claims: it finishes its run (--force: ends it now), and only start lifts it^cmd_stop"
  "start^<box>^Lift a stop: the box comes up on duty, and the host tick wakes it when its board has work^cmd_start"
  "pause^<box>^Freeze a running member exactly where it is; resume continues the same session, however long from now^cmd_pause"
  "resume^<box>^Continue a paused member's session (on a stopped member, the same as start)^cmd_resume"
  "unhire^<box> [--logout]^Take a member off duty: its claims go back to the board, its box is disarmed, stopped and kept^cmd_unhire"
  "park^<box> [<owner/repo>#<n>] [--force|--abort]^Set a member's current task aside, still its own: its run ends, its work is saved, and it takes other work^cmd_park"
  "unpark^<box> [<owner/repo>#<n>]^Make a parked task the member's next work^cmd_unpark"
  "cancel^<box> [<owner/repo>#<n>] [--force|--abort]^Hand a member's current task back to ready: its run ends, its work and handoff note are kept; it stays on duty^cmd_cancel"
  "finish^<box>^No new claims: the member stays on duty and finishes what it holds; start lifts it^cmd_finish"
  "logout^<box> gh|agent|tg^Remove a member's login from its box; it cannot work until one is set again^cmd_logout"
  "login^<box> gh|agent [<kind>]^Set a member's GitHub or agent credential from stdin: write-only, never read back^cmd_login"
  "creds^list [--json] | add gh <name> | add agent <name> <agent> [<kind>] | add tg <name> | chat [<chat-id>] | rotate <entry> | rm <entry> | assign <box> <entry>[,<entry>] | unassign <box> [<entry>] | push <box> [--entries <entry>,...]^The host credential pool: set once, assigned per member, carried to every box by the system; write-only^cmd_creds"
  "engine^[set <app-id> [--installation <owner>=<id>]... | remove]^The engine's GitHub App: what reads the boards and runs each driver=crew repository's ceremony from the host; set takes the private key on stdin, write-only^cmd_engine"
  "usage^[--since 24h|7d] [--by member|pool|kind] | --json^Sessions, minutes and cost over a window, from the host's store alone^cmd_usage"
  "drain^<box>^Pull a box's evidence and memory into the host's store: a full probe, ingested^cmd_drain"
  "versions^^List installed host versions and mark the current and running trees^cmd_versions"
  "use^<version>^Switch the default host version; report box engines left behind^cmd_use"
  "uninstall^[<version>] [--all] [--force]^Remove one host version or the whole console, with fleet guards^cmd_uninstall"
  "upgrade^<box> | --all [--ref <version-or-git-ref>] [--force]^Ship the engine from this host and re-install it in place^cmd_upgrade"
  "gold^<box> [--force]^Snapshot a box as a gold image — cut PRE-login, credential-free^cmd_gold"
  "floor^[--port <n>] [--bind <a>] [--local] [--user <u>] [--pass <p>] [--roster <path>] [--interval <s>]^Serve the fleet-floor console on IP:PORT^cmd_floor"
  "backup^run | prune | check | snapshots | restore --to <dir> [--snapshot <id> | --host <name>] | status [--json]^Off-host backups of the host's stores and config with restic: take, thin, check, restore and verify, and when the last one succeeded^cmd_backup"
  "service^setup [options] | check | teardown [--purge]^Make this machine's crew service (account, box grant, units), read it back, or remove it — as root^cmd_service"
  "init^[config-dir] | --fleet <id> [--repo <owner/repo>]^Scaffold a new operator fleet definition, or a new empty fleet in the index^cmd_init"
  "box^rm <box> [--logout] [--yes]^Discharge a member: unhire it, stop it, delete its box and everything belonging to it but its history^cmd_box"
  "fleet^rm <id> [--chair] [--yes] | migrate-repo [--keep <owner/name>] [--accept-widen]^Delete an empty fleet: its roster, registries, store and journals; a host chair needs --chair, last built first. migrate-repo moves a fleet's repos.txt to FLEET_REPO (#1014)^cmd_fleet"
  "mirror^[status] | sync | feed [--force] <box>^The host copy of the fleet's repository (HOST_MIRROR=1): where it is and how fresh, fetch it now, or feed a member's replica now (--force: past its seed cap and its wait)^cmd_mirror"
  "queue^[--json] | approve <planner|mechanic> <ref> | reject <planner|mechanic|sentinel> <ref> [--reason <text>] | answer <box>:<id> (--option <id> | --text <words>)^Needs you: what waits on the operator, the operator's yes or no to a proposal, a remedy or a finding, and the answer to an ask^cmd_queue"
  "profiles^^List the role and agent profiles this crew resolves^cmd_profiles"
  "help^[<command>]^This help, or 'crew help <command>' for one command^cmd_help"
)

# Named verb_row, not cmd_row: the `cmd_` prefix marks a VERB IMPLEMENTATION
# and nothing else, so "every cmd_* has a table row" is checkable without an
# exclusion list. An exclusion list is the thing that rots.
verb_row() { local r; for r in "${CMDS[@]}"; do case "$r" in "$1^"*) echo "$r"; return 0 ;; esac; done; return 1; }
verbs()   { local r; for r in "${CMDS[@]}"; do echo "${r%%^*}"; done; }
is_command() { verb_row "$1" >/dev/null 2>&1; }
# locals matter: field() is called from inside dispatch, which holds its own
# row — a global read would clobber the row being dispatched.
field() {
  local r f_syn f_sum f_fn
  r="$(verb_row "$1")" || return 1
  IFS='^' read -r _ f_syn f_sum f_fn <<<"$r"
  case "$2" in syn) echo "$f_syn" ;; sum) echo "$f_sum" ;; fn) echo "$f_fn" ;; esac
}
synopsis_of() { local s; s="$(field "$1" syn)"; echo "crew $1${s:+ $s}"; }

# `adopt` was renamed to `hire`. It stays dispatchable so an old script does
# not break, and it stays OUT of the table so the help does not advertise a
# retired name. Normalizing here rather than in the dispatch `case` means
# `crew help adopt` lands on hire's help too, instead of "unknown command".
normalize_verb() {
  case "$1" in
    adopt) echo "crew: 'adopt' is now 'hire'" >&2; printf 'hire\n' ;;
    *) printf '%s\n' "$1" ;;
  esac
}

# Nearest verb by edit distance — a typo should point somewhere, not just fail.
suggest() {
  verbs | awk -v w="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')" '
    function dist(a, b,   la, lb, i, j, c, prev, cur) {
      la = length(a); lb = length(b)
      for (j = 0; j <= lb; j++) prev[j] = j
      for (i = 1; i <= la; i++) {
        cur[0] = i
        for (j = 1; j <= lb; j++) {
          c = (substr(a, i, 1) == substr(b, j, 1)) ? 0 : 1
          cur[j] = prev[j] + 1
          if (cur[j - 1] + 1 < cur[j]) cur[j] = cur[j - 1] + 1
          if (prev[j - 1] + c < cur[j]) cur[j] = prev[j - 1] + c
        }
        for (j = 0; j <= lb; j++) prev[j] = cur[j]
      }
      return prev[lb]
    }
    BEGIN { best = 99 }
    { d = dist(w, $0); if (d < best) { best = d; hit = $0 } }
    END { if (best <= 2) print hit }'
}

unknown_command() {
  local hint; hint="$(suggest "$1")"
  if [ -n "$hint" ]; then
    echo "crew: unknown command: $1 — did you mean '$hint'?" >&2
  else
    echo "crew: unknown command: $1" >&2
  fi
  echo "try 'crew help' for the command list." >&2
  exit 2
}

usage() {
  cat <<'EOF'
crew — spawn and tend a fleet of role-focused coding agents, on a box host.

USAGE
  crew <command> [<args>] [options]

COMMANDS
EOF
  local r v sum
  for r in "${CMDS[@]}"; do
    IFS='^' read -r v _ sum _ <<<"$r"
    printf '  %-11s %s\n' "$v" "$sum"
  done
  cat <<'EOF'

THE LIFECYCLE — two verbs around one human step in the middle

  create  crew new / crew create-all — infrastructure only. The box is minted
          blank at the role profile's size, then rig converges it into its
          agent's <agent>-box role (the vendor CLI). It has no engine and no
          cron: it does nothing at all until it is hired.
  login   Once per box, and again whenever a credential expires or
          rotates — set, never read back (#765). A token or key on stdin:
              crew login <box> gh                 # a PAT — one identity per box
              crew login <box> agent [<kind>]     # once hired: its profile's kinds
          or the floor's Credentials overlay, which runs the same shell.
          The interactive way still works: box shell <box> (on box 0.11.0
          and later: box shell --user <agent> <box>), then
          gh auth login and <the agent profile's login hint>.
          'crew status' and 'crew up' report who still owes this.
  hire    crew hire / crew hire-all — the box joins the crew: engine
          installed at this tree's version, cron armed, on duty at the next
          five-minute boundary. An idempotent upsert.

  A fleet from scratch: install box and crew, 'crew create-all', log each box
  into GitHub ('crew login <box> gh', or the floor), 'crew hire-all', then each
  agent ('crew login <box> agent'). Steady state afterwards is just 'crew up'.

ONE SERVICE PER MACHINE (#822)

  crew runs as a system service: one install (/opt/crew, /usr/local/bin/crew),
  and everything a fleet owns belongs to the 'crew' account — definitions and
  stores under /var/lib/crew, boxes in its box project, the floor and the
  schedule as systemd units. Once per machine, as root:
      sudo crew service setup         account, group, box grant, units — no fleet:
                                      the floor's world builder makes the first (#831)
      sudo crew service check         read it back; exit 1 on drift
      sudo crew service teardown      units, rule and grant gone; data kept
  Members of the 'crew' group run crew as the service (it re-runs itself via
  sudo). The engine reads the boards as a GitHub App, given on the floor
  (Credentials → Engine) or with: sudo crew engine set <app-id> < key.pem.

SEVERAL FLEETS ON ONE HOST (#814)

  The service carries any number of fleets, /var/lib/crew/fleets/<id>/.
      crew init --fleet <id> --repo <owner/repo>
                                      a new, EMPTY fleet that works that one
                                      repository (or the floor's New room)
      crew --fleet <id> <command>     run one command against that fleet
      crew box rm <box> [--yes]       discharge a member: its box and everything
                                      belonging to it deleted (its history kept)
      crew fleet rm <id> [--yes]      delete an EMPTY fleet; a host chair needs
                                      --chair, mechanic, sentinel, planner in turn
      crew queue approve <source> <ref>
                                      say yes to a planner proposal (P-<n>: the
                                      engine applies it as its App) or a mechanic
                                      remedy (Needs you)
      crew queue reject <source> <ref> [--reason <text>]
                                      say no to a planner proposal, a mechanic
                                      remedy or a sentinel finding (Needs you)
      crew queue answer <box>:<id> (--option <id> | --text <words>)
                                      answer a judgment role's ask (Needs you)
  --fleet may sit anywhere on the line; with one fleet it may be left off.
  A fleet works ONE repository, FLEET_REPO in its fleet.conf (#1014), and a
  project fleet's member has ONE role (#932): both are refused otherwise.
  A fleet still naming its work in repos.txt does not run until migrated:
      crew fleet migrate-repo [--keep <owner/name>] [--accept-widen]
                                      move each fleet's repos.txt to FLEET_REPO;
                                      a fleet listing several keeps one (--keep,
                                      with --fleet) and is split by hand
  A box belongs to exactly one fleet: up, hire and the floor's roster refuse a
  box another fleet lists. The schedule (tick, restart --all, reset --all, with
  no fleet named) walks every fleet in turn; HOST_SCHEDULE=off in a fleet's
  fleet.conf keeps it off that walk. HOST_MAX_RUNNING caps the boxes all fleets
  run together. 'crew floor' serves every fleet as one world at /, the phone
  app at /phone/; a fleet's old address, /f/<id>/, opens its building.

ENVIRONMENT
  CREW_FLEET        A fleet id, as --fleet.
  CREW_FLEETS_DIR   The fleets index (default /var/lib/crew/fleets) — a fixture knob.
  CREW_ETC_DIR, CREW_DATA_DIR
                    /etc/crew and /var/lib/crew, for fixtures and the drill.
  CREW_CONFIG_DIR   Select one fleet definition directory. An invalid value
                    is an error, never a silent fall-through to the examples.
  CREW_ROSTER       Roster-only override, for drills and fixtures. It does
                    NOT select a fleet context.
  CREW_FLOOR_*      PORT, BIND, USER, PASS, INTERVAL, ROSTER — the console's
                    settings, each overridden by the matching flag.
  CREW_SILENT_AFTER Seconds before a box with no tick reads as silent (600).
  CREW_HOST_STATE_DIR
                    Where the host maintenance lock and job log live
                    ($XDG_STATE_HOME/crew).

EXIT STATUS
  0  ok
  1  it went wrong (no box CLI, no roster, incus said no, a guard refused)
  2  you asked wrong (unknown command, bad or missing flag, unknown profile)
  3  lifecycle work completed after a busy restart skip or a down drain wait
  4  nothing was attempted — restart/reset selected no box, or another host
     maintenance job held the lock

EXAMPLES
  # the whole fleet, converged — the verb you run most
  crew up
  crew status

  # one new member, end to end
  crew new claude-builder
  box shell --user claude claude-builder   # (box below 0.11.0: box shell claude-builder)
  crew hire claude-builder

  # the floor: the host as a 3D world (the phone app at /phone/), reachable from the LAN
  crew floor --port 8420

  # your own fleet definition, outside the checkout
  crew init
  $EDITOR ~/.config/crew/fleet.roster

  Docs: https://github.com/heavy-duty/crew
EOF
}

# The synopsis and the summary come from the table; only prose lives here, and
# only where a verb has something to say beyond its summary.
help_cmd() {
  echo "usage: $(synopsis_of "$1")"
  echo
  echo "$(field "$1" sum)."
  case "$1" in
    new) cat <<'EOF'

A roster name takes everything from the roster row. --role and --agent make
an ad-hoc box instead, named <agent>-<role> unless --name says otherwise.
--from clones an existing box or one of its snapshots — that is how a gold
image becomes a new member without a second vendor install.

The box is created and nothing else. Log it in by hand, then hire it.
EOF
      ;;
    hire) cat <<'EOF'

Idempotent: a box already carrying this crew's version is skipped, so
hire is safe to re-run and is what 'crew up' calls. One exception, for a box
named here and never through 'crew up' or hire-all: a box at this version
whose cron is NOT armed (no tick line, and not paused) is re-installed with
its cron armed, because that is what every 'disarmed' note asks hire to do.
A paused box is left to Resume. --force re-bakes anyway,
and overwrites a box whose engine files were modified by hand (which hire
otherwise refuses, same as upgrade); a development tree (a -dev version)
always re-bakes, because two dev trees at the same version are not the same
code.

--ref names a DIFFERENT engine source, resolved on the host (#99): from a
working tree it is a git ref, and from an installed tree it is one of the
versions under versions/. The box never fetches anything itself.

The guard: hiring an OFF-ROSTER box against the production registry is
refused, because that arms a second production agent racing the fleet for
the same work. Narrow its registry first, add it to the roster, or pass
--allow-offroster if arming production is genuinely what you mean.

The other guard: a box whose tenant role never converged is refused, because
hiring installs the engine and arms cron on a box that can never run its
agent — it then wakes every five minutes, fails, and writes the failure to
its own duty.log where nobody is looking. crew reads rig's role marker
(/etc/rig/role) to tell the two apart. A box that cannot be read is refused
too: an unreadable marker is not a converged one. --force overrides both.

'adopt' was this verb's old name and still works.
EOF
      ;;
    up) cat <<'EOF'

The steady-state verb: it creates what is missing, starts what is stopped,
hires what is unhired, and reports who still owes a login. Nothing is ever
deleted — a box on the host but not in the roster is reported and left
alone. --dry-run says what it would do and touches nothing.

A box whose tenant role never converged is SKIPPED, named in the summary,
and reflected in the exit status — one box must not stop the convergence,
and a fleet short a member must not exit 0.
EOF
      ;;
    upgrade) cat <<'EOF'

--all means the ROSTER, not every box on the host: a disarmed box carrying a
real identity and a production registry must not be armed by routine
maintenance. Naming a box explicitly still reaches it — that is a deliberate
act on a known target, which --all is not.

A box's armed state is preserved rather than asserted: an upgrade that arms
a box nobody armed is a behaviour change wearing a version bump's clothes.

A STOPPED box — a member the host tick put to sleep — is woken for its
upgrade and put back to sleep after it: drained to the store first, and left
running only if a duty took its lock while it was up, for the host tick to
stop when it is idle. A box that cannot be started is a FAILED upgrade, named.

A box whose engine files no longer match the version they were installed at
is REFUSED, naming what differs, and nothing is written. Somebody patched
that box; this is the last moment anyone can be told before the patch is
overwritten. 'crew status <box>' lists the files. --force overwrites them.
EOF
      ;;
    restart) cat <<EOF

--all means the ROSTER, never every box on the host. A held or unreadable duty
lock is skipped and makes the command exit 3. After the default of
${RESTART_FORCE_AFTER_HOURS} continuous hours (twice the longest shipped session budget),
the lock is treated as wedged; --force-after changes that threshold for this run.
The override applies only when a valid continuous lock age is available.

Each idle target has stale duty snapshots removed, then is stopped, confirmed
stopped, and started. A stop that does not take is never followed by a start.

This is a SCHEDULED verb (shared/host-crontab.example runs it daily), so it
carries the three things an unattended caller needs — see 'crew help reset',
which shares all of them: the host maintenance lock, the job log at
$HOST_JOB_LOG, and the exit statuses 0 · 1 · 3 · 4 described there.
EOF
      ;;
    resize) cat <<'EOF'

A member's size is its roster line's: size=s|m|l|xl or size=<cpu>/<memory>/<disk>
(6/12GiB/80GiB). A line with none is sized by its role conf. The presets:

  s   2 cpu   4GiB   30GiB      (the triage role's default)
  m   4 cpu   8GiB   60GiB      (builder and reviewer)
  l   8 cpu  16GiB  120GiB
  xl 16 cpu  32GiB  240GiB

--size picks a preset, or default (the role's: the token is removed); --cpu,
--memory and --disk set one figure each, over the preset or the line's size.
With no flags, it reads the size the line asks and the box carries.

A STOPPED box takes it at once. A RUNNING box reads PENDING until its next
restart (a VM's size is only honestly changed stopped), and --restart runs
that restart now, the same graceful one 'crew restart' runs: a running duty
finishes first (--force-after ends it after that many hours), a busy box is
skipped and stays pending. 'crew restart' applies a pending size too.

Refused before anything is written: a disk smaller than the box carries (no
local storage driver shrinks a root: for a smaller box, mint a smaller box),
more CPUs than the host has, more memory for the running boxes than the host
has, or a disk past the whole pool. --force applies past the host anyway.
--dry-run says what it would do and writes nothing. 'crew host' shows the room.
EOF
      ;;
    operator) cat <<'EOF'

The floor's logins, one per person. 'add' takes the password on stdin, or at a
hidden prompt (typed twice) when run at a terminal; --generate makes one and
shows it once. At least 12 characters, no ':'. 'add' on an existing name
replaces its password. 'rm' removes it: that person's next request is refused.

The file is <data dir>/floor-operators (CREW_FLOOR_OPERATORS overrides), mode
0600, one scrypt hash per login and never a password. Under the service the CLI
runs as its account, so any member of its group manages the logins.

Once the file names a login the floor answers to those logins only, and the
shared CREW_FLOOR_USER/CREW_FLOOR_PASS stops opening it; with none left, it
opens with the shared login again. The floor re-reads the file when it changes.
Its journals name the login that acted.
EOF
      ;;
    host) cat <<'EOF'

The host's CPUs and memory, the storage pool box roots its boxes on (when this
account can read it), and the account's grant caps (box grant), beside every
box this account can see: what it carries, and for a roster member what its
line asks, PENDING when they differ. The sums are what is ALLOTTED: incus
reserves neither a VM's memory nor its disk up front, so they can pass the
host and run fine until the boxes fill them. Memory is the one that kills: a
host out of it OOM-kills qemu. --json is what the floor's SIZE section reads.
EOF
      ;;
    # UNQUOTED heredoc, and it is the only one in this case block that is: the
    # floor this paragraph quotes is the declaration's (#679 D11), so it
    # interpolates. There is no other $ or backtick in the text.
    down) cat <<EOF

A plain down waits for each held duty lock, announcing every wait with the box
and lock age. It never escalates. --force performs no drain and calls
'box down <box> --force'; it requires box $CREW_PLATFORM_BOX_MIN or later.
EOF
      ;;
    gold) cat <<'EOF'

Gold images are the bake cache and must carry ZERO credentials, so they are
cut BEFORE the box is logged in. A box with live gh credentials is refused
unless you pass --force, and if you do, treat the result like a credential.
EOF
      ;;
    reset) cat <<EOF

AN 'armed' CHECKPOINT CONTAINS LIVE CREDENTIALS. This is 'crew gold' inverted,
not bypassed: gold REFUSES a logged-in box, and --cut REQUIRES one, because a
checkpoint of a half-built box is worse than none — the restore that uses it
looks like it worked. So the host holding these images IS the trust boundary,
exactly as it is for a gold cut with --force. No crew verb ever exports an
'armed' image, and it is refused as a 'crew new --from' source: cloning one
mints a second box carrying the first box's identity. Ruled and accepted by
the operator, 2026-08-29.

--cut snapshots each box as '$RESET_LABEL', after checking it is logged in AND hired,
and records the engine version it was cut at. LOGGED IN IS BOTH HALVES — 'gh
auth status' and the agent profile's own login probe — because a box that
cannot reach its model is the half-built box this refuses. A box whose engine
stamp is not a version at all is refused too: a version that cannot be
recorded cannot be compared at restore time.

It reclaims first: the reaper runs on demand, and only then is the disk
measured, so a box that is merely one day of transcripts fat is cut rather
than refused. A box still over ${RESET_MAX_USED_PCT}% after reclaiming is REFUSED, naming what
is large, read as root through the host's box incus exec — whatever is inside the image becomes the floor the fleet returns to
forever. CREW_RESET_CUT_MAX_USED_PCT overrides the ceiling, and is read on
this path only.

Without --cut, each box is restored to its '$RESET_LABEL' checkpoint and started.
'box info' is the only thing that knows a label exists, so a box without one
is refused and NAMED — never skipped, and never rolled back to 'bootstrapped'
or 'pristine', which would return a creds-free, unhired box.

The interlock: restoring to a checkpoint cut before the engine moved silently
DOWNGRADES that box. So EVERY verb that installs an engine — 'crew hire',
'crew up', 'crew upgrade' — marks the checkpoint stale BEFORE installing, and
refuses to install if that mark cannot be written; a reset then refuses the
box naming both versions and naming 'crew reset --cut <box>' as the repair.
Marking first is what makes it durable: a mark written afterwards that failed
would leave a box running a new engine and a checkpoint claiming the old one
is current. A checkpoint whose recorded version cannot be read, or is not a
version, is refused the same way and for the same reason: an unknown version
is not a matching one.

A stopped box is restored where it stands — the restore stops it first anyway
— but it is REFUSED for a cut, which reads its login, its engine and its disk
from inside it.

--all means the ROSTER, never every box on the host. A held or unreadable duty
lock is skipped and makes the command exit 3, on #588's contract and its
${RESTART_FORCE_AFTER_HOURS}-hour --force-after default: a reset destroys in-flight work exactly
as a restart does.

--force-after forces the RESTORE path only, and does not apply to --cut: the
cut is skipped on a held lock however old, because the on-demand reaper takes
that same lock and a checkpoint of a box that could not be reclaimed becomes
the floor every later reset returns to.

SCHEDULED AND ON-DEMAND USE. The host schedule fires 'crew restart' daily,
'crew tick' every five minutes, and 'crew reset --all' every Sunday at 05:10 —
the weekly reset returned with the store (#761): a reset drains the box to the
store first and writes its memory back after. Every verb can also be run on
demand. Both verbs carry what a caller with no terminal and nobody watching
needs.

They take one HOST MAINTENANCE LOCK between them, non-blocking, on every
invocation, so the two verbs can never overlap. The later one names the holder,
touches no box, and exits 4. The lock is not limited to cron: an operator
running this by hand during a scheduled run IS the collision it prevents. It
needs 'flock' on PATH and refuses without it rather than running unlocked.

Every run writes its boundary and its whole output to
  $HOST_JOB_LOG
because a cron line carries no redirect. A run that did nothing writes there
too, so silence in that log at a boundary means one thing: cron is dead.
CREW_HOST_STATE_DIR moves the lock and the log together.

The exit status is what a cron mail is read off:
  0  every selected box was acted on
  1  a box FAILED, or was REFUSED (the interlock above is a refusal, and the
     per-box line says so and names the repair)
  3  no failure, but a box was SKIPPED busy
  4  nothing was attempted — no box was selected, or the lock was held
EOF
      ;;
    floor) cat <<'EOF'

The console reads every box over 'box exec' from THIS host and fires operator
actions the same way. Nothing is installed inside a box and no box has to
reach out — the boxes have no inbound path, but the host that runs them has
always had a control channel into them.

It binds 0.0.0.0 by default, because being reachable at IP:PORT is the job.
That makes HTTP Basic auth non-optional: a page that can power-cycle boxes
and start model sessions is not one to leave open on a LAN. Without --pass a
password is generated and printed once, at startup. --local binds loopback
instead, and over plain HTTP on a LAN the password crosses in the clear.

It needs an operator fleet definition and REFUSES under the shipped examples,
like every verb that creates or arms: its buttons resume cron and start model
sessions. 'crew init' scaffolds one; 'crew status' inspects a host without.
--roster selects a roster file, not a fleet — it does not lift the refusal.
EOF
      ;;
    init) cat <<'EOF'

Copies the shipped examples into a fleet definition you own — roster, fleet
config, the two registries, and doctrine paths — and never overwrites an
existing path. Edit them outside the checkout; crew resolves them by
CREW_CONFIG_DIR, then $XDG_CONFIG_HOME/crew, then the working directory,
then the shipped examples.

The login list it prints is a static reading of the roster, not a live
auth check.
EOF
      ;;
    status) cat <<'EOF'

With no box: one row per roster member — state, the engine version it was
hired at, its gh and vendor credential health, and its last duty line. With
a box: that box's engine version and the tail of its duty log.

A box whose duty log has not moved in two tick boundaries reads as stale
rather than flowing. An idle tick is not silent — the engine logs every run
— so silence means no tick RAN, which is a cron problem.

For an UN-HIRED box the note carries whether rig converged its tenant role:
an INCOMPLETE one names the bootstrap recovery rather than 'crew hire', and
'crew hire' refuses it. Every other column here is derived through the
engine, which does not exist until hire — so before hiring, this is the only
column that can carry the failure.
EOF
      ;;
    usage) cat <<'EOF'

Reads the host's store (<config-dir>/store/fleet.sqlite) and asks no box:
the figures are whatever the floor's collector and 'crew drain' have pulled,
so a box that is off still counts. --since takes <n>h or <n>d (default 24h);
--by groups per member (box), per credential pool or per session kind.
Cost is tokens times shared/conf/model-prices.conf, parsed and never
sourced; a session whose model is unpriced counts as unpriced, never as $0.
EOF
      ;;
    drain) cat <<'EOF'

One full probe of the box — every state file under ~/duty and the whole
duty.log — landed in the host's store in one transaction. Idempotent: what
a cadence pull already landed is refused by the store's keys. Run it before
a box is stopped, so the box's last session, held claim and ledgers are
reportable while it is off ('crew status' and the floor then read the store
and say so). A box that does not answer records a failed pull and leaves
every stored row where it was.
EOF
      ;;
    backup) cat <<'EOF'

Backs up the whole host, every fleet at once: each fleet's definition and
store, the host's state (the scheduler's history, the sentinel) and
host.conf, to the restic repository named in /etc/crew/backup.env (a file
only root reads; shared/docs/host-maintenance.md, Backups). Each SQLite
database is copied with SQLite's online backup, never as a live file.
Credential pools, the engine's App key and floor.env are left out.

  run       stage and snapshot; the first run creates the repository
  prune     forget all but 7 daily, 4 weekly and 6 monthly snapshots, then prune
  check     restic check of the repository
  snapshots list the repository's snapshots: id, time and host
  restore   restore this host's latest snapshot into --to <dir> (a new or empty
            directory of yours, not a symlink, outside the live data), then
            verify every database: integrity_check, and the row counts it was
            backed up with. --host <name> takes another host's latest (the old
            machine, restoring onto a new one); --snapshot <id> one snapshot
  status    the last success and its age, and each operation's last outcome;
            exits 1 when the sentinel would alert (a failure, or no success
            in 26 h)

On a service host every subcommand but status runs as root; crew-backup.timer
runs 'run' daily, crew-backup-check.timer 'prune' then 'check' weekly. A
failure or a stale backup opens a sentinel finding: alerted once, and listed
in Needs you.
EOF
      ;;
    disk) cat <<'EOF'

The storage pool the boxes live on, read against two marks in the host
policy: DISK_WARN_PCT (75) and DISK_CRITICAL_PCT (90). Every host pass reads
it. Past the warn mark the host reclaims every member's snapshots outside its
keep list: 'armed', 'bootstrapped', 'pristine' and the gold images. Past the
critical mark the host pass admits nothing, no snapshot is cut ('crew reset
--cut', 'crew gold'), no box is created and no stopped box started ('crew
new', 'up', 'start', 'resume', 'restart', 'upgrade'), and the sentinel opens a
critical finding: alerted once, and listed in Needs you. A level clears two
points under its mark; a pool that cannot be read keeps a critical level,
shown as HELD in 'crew disk', until it reads back under.

  crew disk release   clear a critical level held while the pool cannot be
                      read (a pool renamed, CREW_DISK_POOL wrong, a grant
                      changed); logged with who and when in the disk state
  crew disk gate <box> [<what>]
                      rc 1 and the refusal when the pool would refuse growth
                      for <box>; the floor's start and wake ask it
  crew disk restore-superseded <box> [--yes]
                      a deep sleeper whose wake found it had run without its
                      memory (a sleep-diverged finding): its disk back to
                      'armed', its memory written back from the store, awake.
                      Refused unless its trees were all pushed and what it ran
                      with was set aside; asks first (--yes: does not)

Running guests are trimmed (fstrim -av, as the guest's root) every
DISK_TRIM_HOURS (24; 0 is off) and before every snapshot crew cuts, so space a
guest freed reaches the pool.

  (none)      the pool, its level and the GAP (pool used less every box's
              disk and its snapshots), then each box: its disk, its cap, its
              snapshots with their size, and its last trim. --json is the
              same reading the floor's host view carries
  trim        trim the named running boxes now (--all: the roster's)

What the gap is made of — snapshots incus cannot size, VM disks never
trimmed, cached images, subvolumes no instance owns — is root's to read:
shared/lib/host/pool-holders.sh, run with sudo, itemizes it, and --record
leaves it where this reading and 'crew status' pick it up.
EOF
      ;;
    profiles) cat <<'EOF'

Roles change the engine's duty lifecycle; agent profiles are configuration.
An operator agents/ directory beside the fleet definition overlays the
shipped set, and a same-named profile wins — a profile listed here is
hireable, and one marked [operator] is the operator's copy, not the
shipped one.
EOF
      ;;
  esac
}

show_help() {   # "" → general help
  case "${1:-}" in
    ""|help) usage ;;
    *) is_command "$1" || unknown_command "$1"; help_cmd "$1" ;;
  esac
}

cmd_help() { max_args help 1 "$@"; show_help "$(normalize_verb "${1:-}")"; }

# The last command is the status source returns, under set -e (#1058).
:
