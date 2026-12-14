# cli/lib/core.sh — the fleet's files, its one repository, the CLI's globals
# and its plumbing (die, need_box, the host's fleets). It runs at load time,
# so cli/crew sources it first, where this code stood.
# Sourced by cli/crew; no module runs on its own (#1058).
# shellcheck shell=bash

# config_file NAME — the fleet definition's own copy of NAME, or the shipped
# `examples/` one when the definition has none. This is the fallback the floor
# resolves too (`floor/registry.py`'s `_fleet_source`), so a definition
# carrying no `notify-repos.txt` reads identically on both halves (#488).
#
# On its own lines rather than folded onto one, for the same reason the
# registry family below is: the floor suite extracts each of these from THIS
# file on a `/^name() {/,/^}/` range to assert against the shipped resolver
# instead of a copy, and a one-line function silently over-captures to the
# next closing brace. That matters here more than anywhere — a suite proving
# the two halves agree about a missing file must resolve it the way the
# transport does, not the way the suite thinks the transport does.
config_file() { # NAME
  [ -f "$CONFIG_DIR/$1" ] && printf '%s\n' "$CONFIG_DIR/$1" || printf '%s\n' "$CREW_ROOT/examples/$1"
}
# registry_entries FILE — the repositories one registry file names, as every
# reader of these files defines them: `#` and blank lines are ignored, and an
# entry is its line STRIPPED (#488).
# `|| true` for the same reason box_registry carries it — a file with no entries
# in it exits non-zero, and under `pipefail` that kills the caller.
#
# The strip is what makes this half agree with the floor's `read_entries`,
# which has always emitted `line.strip()`. Without it a hand-indented entry
# compares unequal to the same repository everywhere else — the
# console-vs-transport drift this family exists to make impossible. One `awk` rather than a
# `grep | sed` pipeline: a pipeline here is one more way to red under
# `pipefail` and buys nothing.
#
# On its own lines rather than folded onto one, so that every resolver in this
# family extracts with the same `/^name() {/,/^}/` range. The floor suite pulls
# them out of this file one by one to assert against the SHIPPED resolver
# instead of a copy, and a one-line function silently over-captures to the next
# closing brace.
registry_entries() { # FILE
  awk '{ sub(/^[[:space:]]+/, ""); sub(/[[:space:]]+$/, "") } $0 != "" && $0 !~ /^#/' "$1" 2>/dev/null || true
}
# --- the fleet's one repository (#1014) ---------------------------------------
#
# A fleet works exactly ONE repository, named by its own fleet.conf:
# FLEET_REPO=owner/name. That key replaced repos.txt, the list a definition
# used to carry, and Scope with it — the per-member narrowing of that list
# (repos.d/<box>.txt, #488): one repository leaves nothing to narrow.
#
# A box still carries a work registry, ~/duty/repos.txt, and every duty module
# is still bounded by it. The host writes it now, one line, from FLEET_REPO
# (work_seed_write), so the interlock that refuses out-of-scope work holds as
# before, against one repository; the box-side veto of #886 is unchanged.
#
# READ, NEVER SOURCED: these run over every fleet on the host, and sourcing
# another fleet's fleet.conf would overwrite this one's settings. The floor
# reads the key the same way (floor/fleetrepo.py), and both validate it.
FLEET_REPO_RE='^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+$'
# fleet_repo_valid VALUE — rc 0 when VALUE is one owner/name repository: the
# pattern above, compared byte by byte (C locale: no range matches a letter
# outside ASCII), and a name that is not only dots (`.`, `..`).
fleet_repo_valid() { # VALUE
  local LC_ALL=C
  [[ "$1" =~ $FLEET_REPO_RE ]] && ! [[ "${1#*/}" =~ ^\.+$ ]]
}
# fleet_repo_value RHS — what the shell would assign from `FLEET_REPO=RHS`, as
# far as a repository can be spelled: one word, quoted or not, a trailing
# comment and trailing blanks (space, tab, CR) off. Anything the shell would
# read otherwise — an expansion, an operator, a second word, an unclosed
# quote, a blank right after the `=` — comes back as RHS itself, which is
# never a valid repository, so it is said, never silently dropped.
# floor/fleetrepo.py value() is the same parser, line for line.
fleet_repo_value() { # RHS
  local LC_ALL=C rhs="$1" out="" i=0 j n c c2 rest seg closed
  # Trailing blanks off, then one CR (a CRLF line); a blank left before that
  # CR is a second word to the shell (`o/r \r`), so it is said.
  while [[ "$rhs" == *[$' \t'] ]]; do rhs="${rhs%?}"; done
  [[ "$rhs" != *$'\r' ]] || rhs="${rhs%?}"
  if [[ "$rhs" == *[$' \t'] ]]; then printf '%s\n' "$rhs"; return 0; fi
  [ -n "$rhs" ] || return 0
  case "${rhs:0:1}" in ' '|$'\t') printf '%s\n' "$rhs"; return 0 ;; esac
  n=${#rhs}
  while [ "$i" -lt "$n" ]; do
    c="${rhs:i:1}"
    case "$c" in
      ' '|$'\t')
        rest="${rhs:i}"; rest="${rest#"${rest%%[!$' \t']*}"}"
        [ "${rest:0:1}" = '#' ] || { printf '%s\n' "$rhs"; return 0; }
        break ;;
      "'")
        rest="${rhs:i+1}"
        [[ "$rest" == *"'"* ]] || { printf '%s\n' "$rhs"; return 0; }
        seg="${rest%%"'"*}"; out+="$seg"; i=$((i + 2 + ${#seg})) ;;
      '"')
        j=$((i + 1)); closed=0
        while [ "$j" -lt "$n" ]; do
          c="${rhs:j:1}"
          case "$c" in
            "\\")
              c2="${rhs:j+1:1}"
              case "$c2" in '"'|"\\"|'$'|'`') out+="$c2"; j=$((j + 2)) ;; *) out+="$c"; j=$((j + 1)) ;; esac ;;
            '"') closed=1; break ;;
            '$'|'`') printf '%s\n' "$rhs"; return 0 ;;
            *) out+="$c"; j=$((j + 1)) ;;
          esac
        done
        [ "$closed" -eq 1 ] || { printf '%s\n' "$rhs"; return 0; }
        i=$((j + 1)) ;;
      "\\")
        [ $((i + 1)) -lt "$n" ] || { printf '%s\n' "$rhs"; return 0; }
        out+="${rhs:i+1:1}"; i=$((i + 2)) ;;
      '$'|'`'|';'|'&'|'|'|'<'|'>'|'('|')') printf '%s\n' "$rhs"; return 0 ;;
      *) out+="$c"; i=$((i + 1)) ;;
    esac
  done
  [ -z "$out" ] || printf '%s\n' "$out"
}
# fleet_repo_raw CONF — the last FLEET_REPO assignment in one fleet.conf, an
# `export` one included (the shell sees it), as fleet_repo_value reads it.
# Nothing when unset or set empty. Lines end at \n alone; a NUL byte is read
# as \001 (bash's read would drop it), so a value carrying one is invalid,
# as it is to the floor.
fleet_repo_raw() { # CONF
  local LC_ALL=C line last="" re=$'^[ \t]*(export[ \t]+)?FLEET_REPO=(.*)$'
  [ -r "$1" ] || return 0
  while IFS= read -r line || [ -n "$line" ]; do
    [[ "$line" =~ $re ]] || continue
    last="$(fleet_repo_value "${BASH_REMATCH[2]}")"
  done < <(tr '\000' '\001' <"$1" 2>/dev/null)
  [ -z "$last" ] || printf '%s\n' "$last"
}
# fleet_repo_in CONF / fleet_repo_of DIR / fleet_repo — the fleet's repository
# when FLEET_REPO names one owner/name, and nothing otherwise: an invalid value
# is never handed to `gh` or staged (fleet_repo_problem says why).
fleet_repo_in() { # CONF
  local r
  r="$(fleet_repo_raw "$1")"
  if fleet_repo_valid "$r"; then printf '%s\n' "$r"; fi
  return 0
}
fleet_repo_of() { # DIR
  fleet_repo_in "$1/fleet.conf"
}
fleet_repo() {
  fleet_repo_in "$FLEET_CONF"
}
# fleet_legacy_entries FILE — a pre-#1014 repos.txt (or a repos.d/<box>.txt
# selection) as the box read it (read_repo_list, shared/lib/common/conf.sh):
# a comment cut wherever it starts, every blank gone, empty lines dropped;
# each repository once, in file order.
fleet_legacy_entries() { # FILE
  [ -f "$1" ] || return 0
  # A NUL read as \001, as fleet_repo_in reads it (the floor too): a command
  # substitution would drop it.
  { tr '\000' '\001' <"$1" 2>/dev/null | LC_ALL=C sed -e 's/#.*$//' -e 's/[[:space:]]//g' -e '/^$/d' || true; } | awk '!seen[$0]++'
}
# fleet_repo_in_managed CONF — rc 0 when a FLEET_REPO line sits below crew
# config's managed-block mark: there it is crew config's, not the fleet's.
fleet_repo_in_managed() { # CONF
  [ -f "$1" ] || return 1
  LC_ALL=C awk -v mark="$FLEETCONF_MARK" '$0 == mark { below = 1; next }
    below && /^[ \t]*(export[ \t]+)?FLEET_REPO=/ { f = 1 } END { exit !f }' "$1" 2>/dev/null
}
# fleet_flag DIR — ` --fleet <id>` for a fleet in the index, for messages.
fleet_flag() { # DIR
  local id dir
  while IFS=$'\t' read -r id dir; do
    [ "$dir" != "$1" ] || { printf ' --fleet %s' "$id"; return 0; }
  done < <(fleet_dirs)
  return 0
}
# fleet_repo_problem DIR CONF — why this definition does not run under #1014,
# or nothing (operator, 2026-12-12; review of #1028):
#   - a FLEET_REPO that is not one owner/name;
#   - a FLEET_REPO beside a repos.txt that names anything else;
#   - no FLEET_REPO and a repos.txt still naming the fleet's work: one entry
#     is a migration not yet made, several are a fleet to split first;
#   - per-member scope (repos.d/, notify-repos.d/) not yet put aside.
# floor/fleetrepo.py problem() says the same sentences.
fleet_repo_problem() { # DIR CONF
  local raw legacy n flag scope
  if fleet_repo_in_managed "$2"; then
    printf 'FLEET_REPO in %s is inside the managed block — move it above the marker (%s); one fleet, one repository (#1014)\n' "$2" "$FLEETCONF_MARK"
    return 0
  fi
  raw="$(fleet_repo_raw "$2")"
  if [ -n "$raw" ] && ! fleet_repo_valid "$raw"; then
    printf 'FLEET_REPO=%s in %s is not one owner/name repository — one fleet, one repository (#1014)\n' "$raw" "$2"
    return 0
  fi
  legacy="$(fleet_legacy_entries "$1/repos.txt")"
  n=0; [ -z "$legacy" ] || n="$(wc -l <<<"$legacy" | tr -d ' ')"
  flag="$(fleet_flag "$1")"
  if [ -n "$raw" ]; then
    if [ "$n" -gt 0 ] && [ "$legacy" != "$raw" ]; then
      printf '%s works %s (FLEET_REPO), but its repos.txt still names %s — one fleet, one repository (#1014): it does not run until they agree. Put repos.txt aside with: crew%s fleet migrate-repo --keep %s\n' \
        "$1" "$raw" "$(paste -sd' ' - <<<"$legacy")" "$flag" "$raw"
      return 0
    fi
  elif [ "$n" -eq 1 ]; then
    printf '%s still names its repository in repos.txt, which is no longer read: one fleet, one repository, named by FLEET_REPO in fleet.conf (#1014) — move it there with: crew%s fleet migrate-repo\n' "$1" "$flag"
    return 0
  elif [ "$n" -gt 1 ]; then
    printf '%s works %s repositories (%s) in repos.txt — one fleet, one repository (#1014): it does not run until it is split. Keep one with: crew%s fleet migrate-repo --keep <owner/name>; and make a fleet for each of the others: crew init --fleet <id> --repo <owner/name>\n' \
      "$1" "$n" "$(paste -sd' ' - <<<"$legacy")" "$flag"
    return 0
  fi
  scope="$(registry_scope_leftovers "$1")"
  [ -z "$scope" ] ||
    printf '%s still holds per-member scope (%s), which is no longer read: every member works the fleet'"'"'s one repository (#1014) — put it aside with: crew%s fleet migrate-repo\n' \
      "$1" "$scope" "$flag"
}
# fleet_repo_missing DIR — why DIR's fleet hands a host pass no repository,
# in a phrase: a fleet not migrated yet is said as one (#1028 review M4).
fleet_repo_missing() { # DIR
  local p
  if [ -z "$(fleet_repo_raw "$1/fleet.conf")" ] && [ -n "$(fleet_legacy_entries "$1/repos.txt")" ]; then
    printf 'fleet not migrated (repos.txt) — crew%s fleet migrate-repo\n' "$(fleet_flag "$1")"
    return 0
  fi
  p="$(fleet_repo_problem "$1" "$1/fleet.conf")"
  if [ -n "$p" ]; then printf '%s\n' "$p"; else printf 'no home repository (FLEET_REPO in %s/fleet.conf)\n' "$1"; fi
}
# work_seed_write REPO FILE — the work registry a box carries, as the host
# writes it: a header and the fleet's one repository (none when REPO is
# empty). Byte-stable for one REPO, so the box's provenance check (#886) sees
# an unchanged fleet as unchanged. With REPO empty it is the shipped example
# install.sh compares a box's copy against.
work_seed_write() { # REPO FILE
  {
    printf '# repos.txt — this box'"'"'s work registry, written by crew from FLEET_REPO\n'
    printf '# in the fleet'"'"'s fleet.conf (#1014). One fleet, one repository: every duty\n'
    printf '# module is bounded by the line below. Change FLEET_REPO, not this file — the\n'
    printf '# next staging converges it; a copy changed here is left as it is and said.\n'
    if [ -n "$1" ]; then printf '%s\n' "$1"; fi
  } >"$2"
}
# registry_seed KIND — a FILE holding what a box should carry, for the
# transport to put. `work` is always generated (work_seed_write) and so is a
# TEMPORARY file; `notify` is the fleet's notify-repos.txt itself.
# registry_seed_discard removes what registry_seed generated and leaves the
# fleet's own file alone, so every caller pairs the two.
registry_seed() { # KIND
  local tmp
  case "$1" in
    work) tmp="$(mktemp)"; work_seed_write "$(fleet_repo)" "$tmp"; printf '%s\n' "$tmp" ;;
    notify) printf '%s\n' "$NOTIFY_REPOS_SEED" ;;
    *) die "registry_seed: unknown registry '$1'" ;;
  esac
}
registry_seed_discard() { # KIND PATH
  [ "$1" != work ] || rm -f "$2"
}
# fleet_carried_seed BOX — a temporary FILE naming the repository the OTHER
# roster members work (#794): the fleet's own, when the box has a sibling.
# Staged to the box as duty/fleet-repos.txt, host-owned and overwritten on
# every staging, so a demand a sibling carries under a shared login is logged
# by the box rather than alerted to the operator. A box alone on its roster
# gets a file with only the header: every outside demand stays its to report.
fleet_carried_seed() { # BOX
  local tmp member others=0
  tmp="$(mktemp)"
  while read -r member; do
    if [ -n "$member" ] && [ "$member" != "$1" ]; then others=1; fi
  done < <(roster_names 2>/dev/null)
  {
    printf '# fleet-repos.txt — the repositories the OTHER fleet members work,\n'
    printf '# resolved by crew for box %s (#794). Host-owned: overwritten by the\n' "$1"
    printf '# next crew upgrade or hire. Read by the attention wake only.\n'
    if [ "$others" -eq 1 ]; then fleet_repo; fi
  } >"$tmp"
  printf '%s\n' "$tmp"
}
# agent_conf NAME — the one resolved profile path every reader uses: an
# operator `agents/NAME.conf` beside the fleet definition wins over the
# same-named shipped profile; the shipped set is the fallback (#75). Adding a
# vendor is configuration, so it must not require editing the tracked tree —
# and a name clash resolves to the operator, or a fleet could never adjust a
# vendor it did not invent.
agent_conf() {
  if [ "$CONFIG_IS_OPERATOR" -eq 1 ] && [ -f "$CONFIG_DIR/agents/$1.conf" ]; then
    printf '%s\n' "$CONFIG_DIR/agents/$1.conf"
  else
    printf '%s\n' "$AGENTS_DIR/$1.conf"
  fi
}
# agent_names — every profile name agent_conf can resolve, shipped and
# operator, unsorted and possibly repeated; callers `sort -u`.
agent_names() {
  local f
  for f in "$AGENTS_DIR"/*.conf; do
    if [ -f "$f" ]; then basename "$f" .conf; fi
  done
  if [ "$CONFIG_IS_OPERATOR" -eq 1 ]; then
    for f in "$CONFIG_DIR"/agents/*.conf; do
      if [ -f "$f" ]; then basename "$f" .conf; fi
    done
  fi
}
# shellcheck disable=SC2034  # read in other modules
ROSTER="${CREW_ROSTER:-$CONFIG_DIR/fleet.roster}"
FLEET_CONF="$(config_file fleet.conf)"
NOTIFY_REPOS_SEED="$(config_file notify-repos.txt)"
# shellcheck disable=SC2034  # read in other modules
DOCTRINE_CONF="$(config_file doctrine.conf)"
CREW_REPO="${CREW_REPO:-heavy-duty/crew}"
# Two tick boundaries — the fleet's death rule. MUST equal fleet-floor's
# SILENT_AFTER_S (floor.py: 2 * TICK_S); shared/test/run.sh fails if it does
# not. Kept here rather than in the in-box script so the number lives on the
# host, once per reader, and never inside a box that cannot see either.
SILENT_AFTER_S="${CREW_SILENT_AFTER:-600}"
# These are shared operator verdicts, not display tuning. The floor accepts the
# same override for STUCK and treats an unmatched START as live for six hours;
# shared/test pins both readers so either side moving alone fails loudly.
# shellcheck disable=SC2034  # read in other modules
STUCK_AFTER_S="${CREW_FLOOR_STUCK_AFTER:-$SILENT_AFTER_S}"
# The engine's kill grace, from shared/lib/common/operating-limits.sh:18
# (`session_kill_grace_seconds`), and spelled here rather than sourced because
# that file's own header says nothing sources it directly. A session AT its
# ceiling has not failed yet: `timeout` signals and waits this long before
# SIGKILL, so a lock still held one second past the ceiling is a session being
# killed on schedule, not a wedge.
#
# NOT operator-overridable, and that is the point of naming it: the floor holds
# the same number as a bare constant (fleet-floor/server/floor/units.py), and
# `kill-grace-cli-matches-floor` in shared/test/builder-flow.sh reds if either reader
# moves alone. A knob on one side would leave that pin comparing two defaults
# while the two consoles disagreed in front of the operator (#624 D4).
# shellcheck disable=SC2034  # read in other modules
SESSION_KILL_GRACE_S=60
# The widest ceiling this reader GRADES arithmetically, and the reason it needs
# naming is that the floor has no equivalent: Python's int is unbounded, bash's
# is a fixed-width signed 64. A role conf is operator-editable and nothing
# between it and `session.sh`'s `timeout=${tmo}s` range-checks — GNU `timeout
# 999999999999999999999999 true` exits 0 — so the wire can genuinely carry more
# digits than bash can hold, and both of bash's ways of touching them are
# wrong: `test` fails with `integer expression expected` on stderr, and `$(( ))`
# WRAPS SILENTLY (`10#999999999999999999999999` is 2003764205206896639). Past
# this width the ceiling is not computed with, it is saturated at it — which
# grades identically to the floor's unbounded arithmetic, because 10^18 seconds
# is 31.7 billion years and no lock age off `date +%s` reaches it (#624 D3).
# shellcheck disable=SC2034  # read in other modules
SESSION_CEILING_MAX_S=999999999999999999
# Twice the longest shipped role-session ceiling (builder: 3600s). A normal
# session gets its whole governed budget; a lock held through another whole
# budget is maintenance-wedge evidence rather than ordinary work (#588 D4).
# shellcheck disable=SC2034  # read in other modules
RESTART_FORCE_AFTER_HOURS="${CREW_RESTART_FORCE_AFTER_HOURS:-2}"
# shellcheck disable=SC2034  # read in other modules
RESTART_DRAIN_POLL_S="${CREW_DRAIN_POLL_SECONDS:-10}"
# A cold VM may accept `box start` before its guest agent can serve `box exec`.
# Keep that readiness wait bounded while allowing tests to collapse the clock.
# The one knob #589 D7 left to the builder, with the measurement in the PR
# body: how full a box may be and still be worth freezing into a checkpoint.
# Measured on claude-builder 2026-09-02 — 90% of 58 GiB, of which 45 GiB sits
# OUTSIDE $HOME and 25 GiB of that is two swapfiles providing no swap
# (heavy-duty/box#178). Nothing crew can reclaim moves a box in that state, so
# cutting it would make 90% the floor the fleet restores to every week. 80%
# sits above a swept box's real working set (a crew box's base plus worktrees
# is ~50%) and below the point where the image becomes the drift.
# shellcheck disable=SC2034  # read in other modules
RESET_MAX_USED_PCT="${CREW_RESET_CUT_MAX_USED_PCT:-80}"
# The checkpoint every reset restores to. One label, fixed by the ruling of
# 2026-08-29: `bootstrapped` and `pristine` are NOT reset targets, and this is
# spelled once so no branch can drift into a fallback (#589 D-out).
# shellcheck disable=SC2034  # read in other modules
RESET_LABEL=armed
# shellcheck disable=SC2034  # read in other modules
RESTART_READY_ATTEMPTS="${CREW_RESTART_READY_ATTEMPTS:-60}"
# shellcheck disable=SC2034  # read in other modules
RESTART_READY_POLL_S="${CREW_RESTART_READY_POLL_SECONDS:-2}"

# --- host maintenance state (#590) -------------------------------------------
# What an unattended restart/reset caller needs, which neither verb owed on
# its own: a lock, so the scheduled restart and an on-demand reset can never
# overlap; and a log, because the cron line carries no redirect and its stdout
# goes to mail nobody reads on Monday. Both live in the VERB and neither in the
# cron line — the whole charter of shared/host-crontab.example, inherited from
# the on-box side, where locking and redirecting in the crontab drifted five
# ways.
#
# Under XDG_STATE_HOME because that is what it is: host-side runtime evidence,
# not configuration. The explicit override exists for fixtures. Every fleet on
# a host shares it: the epoch each member's staging took (#1014,
# restage-epoch/) lives here so a member moved between fleets is known, and
# two fleets given two state dirs would not see each other's records.
# On a service host, the service's own data dir (#822).
if [ "$SERVICE_ON" -eq 1 ]; then HOST_STATE_DIR="${CREW_HOST_STATE_DIR:-$CREW_DATA_DIR/state}"
else HOST_STATE_DIR="${CREW_HOST_STATE_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/crew}"; fi
# shellcheck disable=SC2034  # read in other modules
HOST_JOB_LOG="$HOST_STATE_DIR/host-maintenance.log"
# shellcheck disable=SC2034  # read in other modules
HOST_JOB_LOCK="$HOST_STATE_DIR/.host-maintenance.lock"
# tick.sh's number, for tick.sh's reason: a log that grows without bound is a
# disk-full incident on the host that runs the fleet.
# shellcheck disable=SC2034  # read in other modules
HOST_JOB_LOG_MAX=5242880

# The maintenance verbs' exit statuses, spelled once. 1 and 2 keep crew's
# fleet-wide meanings (the world went wrong · you asked wrong); 3 is #588's
# contract and does not move. 4 is this issue's addition, and it exists because
# a cron mail has nothing but this number to read: "nothing was attempted"
# and "everything I attempted worked" are different facts, and the schedule is
# exactly where they get confused — a `reset --all` that skipped the whole run
# behind the lock used to be indistinguishable from one that restored the fleet.
# shellcheck disable=SC2034  # read in other modules
EXIT_BOX_FAILED=1
# shellcheck disable=SC2034  # read in other modules
EXIT_SKIPPED_BUSY=3
# shellcheck disable=SC2034  # read in other modules
EXIT_NOTHING_TO_DO=4

# Two failures, two exit codes — because crew is called from scripts and from
# `crew up` loops, and "the fleet is broken" and "you typo'd" used to return
# the same 1. The line between them (#97):
#
#   2  the fault is in the INVOCATION — an unknown command, a missing,
#      unknown or conflicting flag, or an argument naming something the
#      CONFIGURATION does not define (an agent or role with no profile, a
#      box with no roster row). Nothing was attempted.
#   1  the fault is in the WORLD — the box CLI is absent, no roster file,
#      the box already exists, incus said no, a guard refused. You asked
#      correctly and the answer was no.
#
# The rule that decides the near-misses: the roster and the profiles are
# CONFIGURATION, so naming something absent from them is 2; boxes and the
# daemon are STATE, so their absence is 1. `crew hire nosuchbox` is 1 (the
# box is not there yet), `crew new --agent nosuchvendor` is 2 (no such
# profile is defined anywhere).
die() { echo "crew: $*" >&2; exit 1; }         # 1 = it went wrong
usage_error() { echo "crew: $*" >&2; echo "try 'crew help'." >&2; exit 2; }  # 2 = you asked wrong
need_box() {
  command -v box >/dev/null || die "the 'box' CLI is not on PATH — crew runs on a box host"
  # The door into a box is decided once, in this shell, so every box_in after
  # it reuses the answer (#792). An unreadable box version refuses here.
  box_entry_resolve_mode || exit 2
}
# The agent a roster box is entered as on box 0.11.0 (#792): its roster line's
# agent column. A box off the roster falls through to box-entry.sh's own read.
box_entry_agent_of() { roster_line "$1" | awk '{print $1}'; }

# The examples fallback is a definition NOBODY WROTE, and it must not be able
# to create infrastructure or arm cron (#216). Resolution ends at
# $CREW_ROOT/examples only when a host has no operator config at all, and
# before this that host presented as a fully configured seven-box fleet:
# `crew up` created seven boxes and armed cron against the three live
# repositories the shipped registry then named, with nothing in the output
# saying the definition was not the operator's. The shipped registry ships
# empty now, which closes the "aimed at somebody else's boards" half; this
# closes the other half — a scaffold is a thing to READ, never a mandate to
# act on.
#
# WHERE THESE ARE CALLED FROM is the load-bearing part, and it follows crew's
# own two-exit-code split above: a malformed invocation is diagnosed FIRST and
# still exits 2, because the operator asked wrong before the world could
# answer. The refusal is a WORLD fault — you asked correctly and the answer is
# no — so it exits 1, and every call site sits after that verb's argument
# parsing (and after resolve_engine, which is where a bad --ref earns its 2)
# and before that verb's first mutation.
# no_fleet_yet — #831: a crew host whose fleet index is empty. A crew server
# starts with no fleets; the first is made from the floor (New fleet) or with
# `crew init --fleet <id>`. The examples are never read for it.
no_fleet_yet() {
  [ "$CONFIG_IS_OPERATOR" -eq 0 ] && { [ "$SERVICE_ON" -eq 1 ] || [ -n "${CREW_FLEETS_DIR:-}" ]; }
}

require_operator_config() { # VERB
  if [ "$CONFIG_IS_OPERATOR" -eq 1 ]; then return 0; fi
  if no_fleet_yet; then
    die "$1: no fleet on this host yet — create one: the floor's New fleet, or crew init --fleet <id>"
  fi
  die "$1 refuses under the shipped example fleet definition at $CONFIG_DIR.
  Nobody configured this host, so there is nothing here to create or arm: the
  examples are a scaffold to read, not a fleet to run. crew runs as a system
  service (#822) —
    sudo crew service setup          # once per machine
    crew init --fleet <id>           # a fleet, or the floor's New fleet
  then add members and name its one repository (FLEET_REPO in its fleet.conf, #1014) and run again. 'crew status', 'crew profiles' and 'crew up --dry-run' keep
  working here, which is how you inspect a host in this state."
}

# The read-only half of the same rule. `status`, `profiles` and `up --dry-run`
# are how someone INSPECTS an unconfigured host, so they keep working — but
# they say what they are reading, because the reported symptom was a table
# nobody could tell from a configured fleet's.
#
# On stderr deliberately: these verbs print tables, and a banner mixed into
# the rows is a second thing every reader of that stdout has to filter. A
# terminal shows both; a pipe keeps the rows it asked for.
fallback_banner() {
  if [ "$CONFIG_IS_OPERATOR" -eq 1 ]; then return 0; fi
  if no_fleet_yet; then
    echo "crew: no fleet on this host yet — create one: the floor's New fleet, or crew init --fleet <id>" >&2
    return 0
  fi
  echo "crew: NOTE this host has NO operator fleet definition." >&2
  echo "crew: reading the shipped examples at $CONFIG_DIR — a scaffold, not an operator definition." >&2
  echo "crew: 'sudo crew service setup' sets this host up; until then no verb here will create a box or arm cron." >&2
}

# --- the host's fleets (#814) ---------------------------------------------------
#
# fleet_dirs — "<id>\t<dir>" per fleet definition on this host: every directory
# of the index that holds a fleet.roster, by name. These are the definitions
# the service owns, which is what a walk over the host or a one-fleet-per-box
# check may read.
fleet_dirs() {
  local d id
  [ -d "$(fleets_dir)" ] || return 0
  for d in "$(fleets_dir)"/*/; do
    [ -f "$d/fleet.roster" ] || continue
    id="$(basename "$d")"
    valid_fleet_id "$id" || continue
    printf '%s\t%s\n' "$id" "$(cd "$d" && pwd)"
  done
}
# this_fleet_id — the id of the fleet this invocation resolved: its index name,
# or the directory itself for a CREW_CONFIG_DIR outside the index.
this_fleet_id() {
  local id dir
  while IFS=$'\t' read -r id dir; do
    [ "$dir" != "$CONFIG_DIR" ] || { printf '%s\n' "$id"; return 0; }
  done < <(fleet_dirs)
  printf '%s\n' "$CONFIG_DIR"
}
roster_names_in() { # DIR — the member names of one fleet's roster
  [ -f "$1/fleet.roster" ] || return 0
  awk '!/^[[:space:]]*(#|$)/ {print $1}' "$1/fleet.roster"
}
# fleet_claiming_box BOX — the id of ANOTHER fleet on this host whose roster
# names BOX, or nothing. A box belongs to exactly one fleet: two fleets that
# both list it would both tick it, restart it and reset it.
fleet_claiming_box() { # BOX
  local id dir
  while IFS=$'\t' read -r id dir; do
    [ "$dir" != "$CONFIG_DIR" ] || continue
    if grep -qxF -- "$1" <<<"$(roster_names_in "$dir")"; then printf '%s\n' "$id"; return 0; fi
  done < <(fleet_dirs)
  return 0
}
# off_roster_lines — box names on stdin, one per line, printed indented; a box
# another fleet on this host lists says which, so "not in the roster" never
# reads as "nobody's" when it is simply another fleet's member.
off_roster_lines() {
  local name other
  while read -r name; do
    [ -n "$name" ] || continue
    other="$(fleet_claiming_box "$name")"
    if [ -n "$other" ]; then echo "  $name  (fleet $other)"; else echo "  $name"; fi
  done
}
refuse_foreign_fleet_box() { # BOX VERB
  local other
  other="$(fleet_claiming_box "$1")"
  [ -z "$other" ] ||
    die "$2 refuses $1: fleet '$other' on this host already lists it, and a box belongs to exactly one fleet (both would tick, restart and reset it). Take it out of that fleet's roster first."
}

# `--flag` with no value is a malformed invocation and must exit 2 like every
# other one. Reading "$2" directly under `set -u` makes BASH kill the process
# with its own "unbound variable" and exit 1 — so `crew new --agent` reported
# "the fleet is broken" for a typo, which is the exact confusion the split
# above exists to end. `${2:?...}` has the same defect: it is bash's error and
# bash's exit code, not ours (codex, review of #106).
#
# Called as `need_value "$@"` from inside the option's case branch, where "$1"
# is the flag and "$2" is its value if one was given. An EMPTY value is
# refused too, matching what the `${2:?}` sites already did.
need_value() { { [ "$#" -ge 2 ] && [ -n "$2" ]; } || usage_error "$1 needs a value"; }

# ...and the mirror of that: an argument BEYOND the synopsis was silently
# ignored. `crew help hire unexpected` printed hire's help and exited 0
# (codex, round 2 of #106), and `crew profiles junk` / `crew down junk` did
# the same. A verb whose parser is a while-loop already refuses these; the
# ones that read "${1:-}" positionally never looked. The table declares each
# synopsis, so the count comes from there rather than from a second opinion.
max_args() {  # $1 = verb, $2 = how many it accepts, then "$@" as given
  local verb="$1" max="$2"; shift 2
  [ "$#" -le "$max" ] || usage_error "too many arguments (usage: $(synopsis_of "$verb"))"
}


# The tree's own version, read in ONE place — `crew --version` says it out
# loud, and hire/upgrade stamp it onto a box (#94), so a box can name the
# release that put its engine there. crew_version is deliberately STRICT: a
# missing VERSION must fail the stamp loudly rather than write "unknown" onto
# a box. Only the display wrapper tolerates its absence.
crew_version() { head -1 "$CREW_ROOT/VERSION" | tr -d '\r\n'; }
version() { echo "crew $(crew_version 2>/dev/null || echo unknown) ($CREW_ROOT)"; }

# The last command is the status source returns, under set -e (#1058).
:
