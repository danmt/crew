# cli/lib/box.sh — the door into a box (bxn, bxput), staging the engine and
# the fleet definition, the roster, and making a box.
# Sourced by cli/crew; no module runs on its own (#1058).
# shellcheck shell=bash


# EVERY `box exec` in this file takes stdin from /dev/null.
#
# `box exec` forwards stdin the way ssh does, so inside a
# `while read … done < <(read_roster)` the FIRST iteration drained the roster
# FIFO: `read` then hit EOF and the loop exited cleanly, rc=0, with N-1 boxes
# silently missing. `crew status` reported one of three boxes and `crew up`
# converged one box and called it success (#48) — no error either time, which
# is what made it survive a real-host run.
#
# Safe at every call site: all of them pass the script as an ARGUMENT.
# vendor_probe is the one helper that legitimately ships data over stdin, and
# it has its own `<"$(agent_conf "$2")"` redirect — which is exactly why it
# never broke.
#
# Those two are the ONLY places `box exec` appears in this file, and the test
# suite asserts that count. Routing every caller through a helper is what makes
# "stdin is always pinned" checkable at all: before, the redirect was a thing
# each call site had to remember, and the two that forgot were the two in
# roster loops.
bxn() { box_in "$1" -- bash -lc "$2" </dev/null; }

# credentials_line BOX — the export's one answer off a running box (#765):
# the LAST `CREDS1 …` or `CREDS-FAIL …` line, so a login banner before it is
# not the answer; nothing when the box said neither.
credentials_line() {
  bxn "$1" "$(host_credentials_export_sh)" 2>/dev/null | tr -d '\r' \
    | sed -n 's/^\(CREDS1 .*\|CREDS-FAIL.*\)$/\1/p' | tail -1
}

# bxpipe BOX SCRIPT DATA — the one exec site whose stdin is DATA, piped from
# this shell (#765): a credential to set, the credentials a reset carries.
# Never the caller's stdin — inside a roster loop that would drain the roster
# — and never a file: DATA crosses the host in memory only.
bxpipe() { printf '%s' "$3" | box_in "$1" -- bash -lc "$2"; }

# bxput is the one other stdin-bearing box channel: atomically stage one host
# file without requiring it to be tracked by git in the box's checkout.
bxput() { # BOX SOURCE DESTINATION
  local box_name="$1" source_file="$2" destination="$3" remote_script
  remote_script="
    set -euo pipefail
    destination=\"\$HOME/$destination\"
    mkdir -p \"\$(dirname \"\$destination\")\"
    tmp=\$(mktemp \"\$(dirname \"\$destination\")/.crew-stage.XXXXXX\")
    cat >\"\$tmp\"
    mv \"\$tmp\" \"\$destination\"
  "
  box_in "$box_name" -- bash -lc "$remote_script" <"$source_file"
}

# resolve_engine REF — select one host-side engine source and set the
# ENGINE_* globals consumed by stage_engine. A checkout resolves Git refs;
# an installed tree resolves its current engine or versions/<version>.
# The six failures below split along the same line as the rest of the file
# (codex, round 3 of #106): three are INVOCATION faults and exit 2 — a ref
# whose SHAPE can never be valid, a ref that resolves to nothing, and a ref in
# the wrong form for the mode. Nothing is attempted in any of them. The other
# three exit 1 because the world is wrong rather than the asking: the ref is
# real but its tree has no VERSION, the version directory is missing, or the
# directory's VERSION contradicts its own name.
resolve_engine() {
  local ref="${1:-HEAD}" version_root
  case "$ref" in -*) usage_error "engine ref must not begin with '-': '$ref'" ;; esac
  ENGINE_GIT_REF=""
  if git -C "$CREW_ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    git -C "$CREW_ROOT" rev-parse --verify "$ref^{commit}" >/dev/null 2>&1 \
      || usage_error "working-tree mode cannot resolve git ref '$ref'"
    ENGINE_VERSION="$(git -C "$CREW_ROOT" show "$ref:VERSION" 2>/dev/null | head -1 | tr -d '\r\n')"
    [ -n "$ENGINE_VERSION" ] || die "working-tree git ref '$ref' has no VERSION"
    ENGINE_MODE="working-tree git ref $ref"
    ENGINE_ROOT="$CREW_ROOT"
    ENGINE_GIT_REF="$ref"
  else
    if [ "$ref" = HEAD ]; then
      version_root="$CREW_ROOT"
      ENGINE_MODE="installed current engine"
    else
      if [[ ! "$ref" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[A-Za-z0-9][A-Za-z0-9.-]*)?$ ]]; then
        usage_error "installed-tree mode expects --ref <installed-version>, not '$ref'"
      fi
      version_root="$CREW_ROOT/versions/$ref"
      ENGINE_MODE="installed version $ref"
    fi
    if [ ! -f "$version_root/VERSION" ] || [ ! -d "$version_root/shared" ]; then
      die "$ENGINE_MODE is unavailable under $version_root"
    fi
    ENGINE_VERSION="$(head -1 "$version_root/VERSION" | tr -d '\r\n')"
    [ "$ref" = HEAD ] || [ "$ENGINE_VERSION" = "$ref" ] \
      || die "installed version directory '$ref' contains VERSION '$ENGINE_VERSION'"
    ENGINE_ROOT="$version_root"
  fi
  echo "  engine source: $ENGINE_MODE → crew@$ENGINE_VERSION"
}

# cleanup_staged_engine BOX — best-effort rollback for a failure between the
# engine upload and the install wrapper that normally owns this cleanup.
cleanup_staged_engine() {
  bxn "$1" 'rm -rf ~/.crew-engine-stage ~/.crew-engine.tgz' >/dev/null 2>&1 || true
}

# stage_engine BOX — archive the resolved host engine, atomically upload it,
# and extract it into a disposable box-side staging directory.
stage_engine() {
  local box_name="$1" archive
  archive="$(mktemp)"
  if [ -n "$ENGINE_GIT_REF" ]; then
    if ! git -C "$CREW_ROOT" archive --format=tar.gz \
      --output="$archive" "$ENGINE_GIT_REF" shared VERSION; then
      rm -f "$archive"
      return 1
    fi
  elif ! tar czf "$archive" -C "$ENGINE_ROOT" shared VERSION; then
    rm -f "$archive"
    return 1
  fi
  if ! bxput "$box_name" "$archive" '.crew-engine.tgz'; then
    rm -f "$archive"
    cleanup_staged_engine "$box_name"
    return 1
  fi
  rm -f "$archive"
  # shellcheck disable=SC2016  # expanded by bash inside the box
  if ! bxn "$box_name" '
    set -euo pipefail
    stage="$HOME/.crew-engine-stage"
    archive="$HOME/.crew-engine.tgz"
    cleanup_failed() {
      rc=$?
      if [ "$rc" -ne 0 ]; then rm -rf "$stage" "$archive"; fi
      return "$rc"
    }
    trap cleanup_failed EXIT
    rm -rf "$stage"
    mkdir -p "$stage"
    tar xzf "$archive" -C "$stage"
    test -f "$stage/shared/install.sh"
    test -f "$stage/VERSION"
  '; then
    cleanup_staged_engine "$box_name"
    return 1
  fi
}

# install_staged_engine BOX ARGS — retire the obsolete box-side checkout,
# run the selected host engine, and remove staging on every exit path.
install_staged_engine() {
  local box_name="$1" install_args="$2"
  bxn "$box_name" "
    set -euo pipefail
    stage=\"\$HOME/.crew-engine-stage\"
    archive=\"\$HOME/.crew-engine.tgz\"
    cleanup() { rm -rf \"\$stage\" \"\$archive\"; }
    trap cleanup EXIT
    if [ -e \"\$HOME/crew\" ]; then
      retired=\"\$HOME/crew.retired\"
      if [ -e \"\$retired\" ]; then
        retired=\"\$HOME/crew.retired.\$(date -u '+%Y%m%dT%H%M%SZ')\"
      fi
      mv \"\$HOME/crew\" \"\$retired\"
      echo \"crew: retired obsolete box-side engine source ~/crew to \${retired#\$HOME/}\"
    fi
    \"\$stage/shared/install.sh\" $install_args
  "
}

# stage_agent_profiles BOX — every operator agents/*.conf into the seed dir
# install.sh reads. The seed dir is emptied FIRST even when the operator has
# no agents/ at all: a profile staged by a previous install and since deleted
# from the fleet definition must not resurrect from a stale seed.
#
# The timing is the contract (#75): install.sh refuses an unknown agent
# profile BEFORE it creates conf/agents, so a profile that only arrived with
# the conf copy would fail its own validation — the seed has to be on the box
# before install.sh runs, which is exactly when this stage runs.
stage_agent_profiles() { # BOX
  local box_name="$1" profile
  bxn "$box_name" 'rm -rf ~/duty/.crew-seed-agents' || return 1
  if [ "$CONFIG_IS_OPERATOR" -eq 1 ] && [ -d "$CONFIG_DIR/agents" ]; then
    for profile in "$CONFIG_DIR"/agents/*.conf; do
      if [ -f "$profile" ]; then
        bxput "$box_name" "$profile" "duty/.crew-seed-agents/$(basename "$profile")" || return 1
      fi
    done
  fi
  return 0
}

# stage_registry_examples BOX — the shipped examples install.sh compares an
# unrecorded box copy against. The work one is the registry crew writes for a
# fleet naming no repository (#1014): examples/ no longer ships a repos.txt.
stage_registry_examples() { # BOX
  local box_name="$1" example rc=0
  if [ "$CONFIG_IS_OPERATOR" -eq 0 ]; then return 0; fi
  example="$(mktemp)"
  work_seed_write "" "$example"
  bxput "$box_name" "$example" 'duty/.crew-example-repos.txt' &&
    bxput "$box_name" "$CREW_ROOT/examples/notify-repos.txt" \
      'duty/.crew-example-notify-repos.txt' || rc=1
  rm -f "$example"
  return "$rc"
}

# stage_planner_watch BOX — on the planner's box, the repositories it reads beside
# its own (#938): every project fleet's, as the host holds them now.
stage_planner_watch() {
  local f rc=0 chair
  chair="$(sched_fleet_id)"
  sched_is_chair "$chair" || return 0
  f="$(mktemp)"
  case "$chair" in
    planner)
      planner_watch_repos >"$f"
      bxput "$1" "$f" 'duty/planner-repos.txt' || rc=1
      # What each repository's work cost (#944), for the weekly digest.
      if cmd_usage --json >"$f" 2>/dev/null; then bxput "$1" "$f" 'duty/spend.json' || true; fi ;;
    sentinel)
      # The open findings with their evidence (#941): all the sentinel reads.
      local -a args; mapfile -t args < <(sentinel_args)
      sentinel_py evidence "${args[@]}" >"$f" 2>/dev/null && bxput "$1" "$f" 'duty/sentinel-evidence.json' || rc=1 ;;
  esac
  rm -f "$f"; return "$rc"
}
stage_fleet_definition() { # BOX
  local box_name="$1" runtime_conf work_seed notify_seed carried_seed
  runtime_conf="$(mktemp)"
  {
    cat "$FLEET_CONF"
    printf '\n# Resolved from the selected fleet directory doctrine.conf.\n'
    cat "$DOCTRINE_CONF"
    # The host's trusted minters (#937): the planner's login, and any the
    # operator named in host.conf, over whatever this fleet set itself.
    local minters
    minters="$(policy_value TRUSTED_MINTERS)"
    if [ -n "$minters" ]; then
      printf '\n# Staged from the host policy (host.conf TRUSTED_MINTERS, #937).\n'
      printf 'TRUSTED_MINTERS="%s"\n' "$minters"
    fi
    # The planner's autonomy and planning hour (#938), from the host's policy.
    printf '\n# Staged from the host policy (host.conf, #938).\n'
    printf 'PLANNER_AUTONOMY="%s"\nPLANNER_PLAN_HOUR="%s"\nMECHANIC_AUTONOMY="%s"\n' "$(policy_value PLANNER_AUTONOMY)" "$(policy_value PLANNER_PLAN_HOUR)" "$(policy_value MECHANIC_AUTONOMY)"
    # A role as a service that cannot be woken yet — its box has no unit, set
    # up before #1040 (svc_unit_why): the box answers instead, so its duty is
    # not told to stand down.
    local _svr
    for _svr in $SVC_ROLES; do
      if [ -n "$(svc_unit_why "$_svr" "$CONFIG_DIR")" ]; then
        printf '\n# The %s service cannot be woken (no unit in its box yet: crew %s init --service): this box answers.\n%s_SERVICE_BOX=\n' "$_svr" "$_svr" "${_svr^^}"
      fi
    done
  } >"$runtime_conf"
  # Resolved ONCE and held in a variable, not called inline twice. The work
  # registry is a generated file (registry_seed, above), so an inline call
  # in the `bxput` chain would leak one temp file per staging and leave nothing
  # holding its name to remove — the same reason $runtime_conf is a local.
  work_seed="$(registry_seed work)"
  notify_seed="$(registry_seed notify)"
  carried_seed="$(fleet_carried_seed "$box_name")"
  if bxput "$box_name" "$ROSTER" 'duty/fleet.roster' &&
     bxput "$box_name" "$carried_seed" 'duty/fleet-repos.txt' &&
     bxput "$box_name" "$runtime_conf" 'duty/conf/fleet.conf' &&
     bxput "$box_name" "$work_seed" 'duty/.crew-seed-repos.txt' &&
     bxput "$box_name" "$notify_seed" 'duty/.crew-seed-notify-repos.txt' &&
     stage_registry_examples "$box_name" &&
     stage_agent_profiles "$box_name" &&
     stage_planner_watch "$box_name"; then
    rm -f "$runtime_conf" "$carried_seed"
    # The panel this member now holds (#879): the floor names a member staged
    # with an older one, since the fleet's setting reaches a box only here.
    if mkdir -p "$CONFIG_DIR/store/staged" 2>/dev/null; then
      sed -n 's/^FLEET_BENCH=//p' "$FLEET_CONF" | tail -1 | tr -d "\"'" >"$CONFIG_DIR/store/staged/$box_name.bench" 2>/dev/null || true
      # And the work registry it was given (#886): the tick sets nothing aside
      # for a repository a member's box was never staged with.
      grep -v '^[[:space:]]*#' "$work_seed" 2>/dev/null | awk 'NF { print $1 }' >"$CONFIG_DIR/store/staged/$box_name.repos" 2>/dev/null || true
    fi
    registry_seed_discard work "$work_seed"
    registry_seed_discard notify "$notify_seed"
    # The operator's task orders (#1013), whole, as the host holds them now.
    task_stage "$box_name" || true
    return 0
  fi
  rm -f "$runtime_conf" "$carried_seed"
  registry_seed_discard work "$work_seed"
  registry_seed_discard notify "$notify_seed"
  bxn "$box_name" 'rm -f ~/duty/.crew-seed-repos.txt ~/duty/.crew-seed-notify-repos.txt ~/duty/.crew-example-repos.txt ~/duty/.crew-example-notify-repos.txt; rm -rf ~/duty/.crew-seed-agents' || true
  return 1
}

registry_install_arg() {
  if [ "$CONFIG_IS_OPERATOR" -eq 1 ]; then printf '%s' '--converge-registries'; fi
}

box_names() {
  box list --json 2>/dev/null | jq -r '.[].name' 2>/dev/null \
    || box list 2>/dev/null | awk 'NR>1 {print $1}'
}
box_exists() { local names; names="$(box_names)"; grep -qx -- "$1" <<<"$names"; }

# box_state NAME — the box's lifecycle state, lowercased; "?" when the payload
# cannot be read.
#
# `box info --json` returns an ARRAY. Two call sites filtered it as an object
# (`.state // .status`), so jq died with `Cannot index array with string
# "state"` — and because both were command substitutions under `set -euo
# pipefail`, jq's rc=5 killed the whole command (#47). `crew status` printed
# its header and stopped, which reads like an empty roster rather than a
# crash; `crew up` did the same on the first EXISTING box, and that is the
# steady-state convergence verb. Neither had ever worked on a populated fleet.
#
# `.state` is an object in the real payload, so `.[0].status` must come first.
# The `|| true` and the `${s:-?}` are the parts that matter long-term: a future
# shape change must degrade to "?", not kill the command. box_names makes the
# identical call and survived only because it had a fallback.
box_state() {
  local s
  s="$(box info "$1" --json 2>/dev/null \
    | jq -r 'if type == "array" then (.[0] // {}) else . end
             | .status // (.state | if type == "object" then .status else . end) // "?"' 2>/dev/null \
    | head -1 | tr -d '\r' | tr '[:upper:]' '[:lower:]' || true)"
  printf '%s\n' "${s:-?}"
}

# Roster reader: <name> <agent> <role> [<from-box>/<snap>]; comments/blanks
# skipped. roster_line prints "agent role from" for one name.
# A `creds=<entry>,…` token (#774) may follow the role and the from column; it
# is stripped here, so every positional reader of the roster — `read -r name
# agent role from` across this file — reads exactly the line it always read.
# roster_creds_of (shared/lib/host/pool.sh) is the one reader of the token.
# A `model=<name>` token (#915) is stripped the same way: the box's engine is
# its reader, from the roster staged into it, and install.sh checks the name.
# A `size=<spec>` token (#922) likewise: roster_size_of reads it. And a
# `sleep=<n>d|<n>h|never` token (#993): sleep_token_of reads it.
read_roster() { grep -vE '^[[:space:]]*(#|$)' "$ROSTER" | sed -E 's/[[:space:]]+(creds|model|size|sleep)=[^[:space:]]*//g'; }
roster_line() { read_roster | awk -v n="$1" '$1 == n {print $2, $3, $4; exit}'; }
roster_names() { read_roster | awk '{print $1}'; }
install_identity_args() { # NAME AGENT ROLE — shell words for remote install.sh
  local names
  names="$(roster_names)"
  if grep -qx -- "$1" <<<"$names"; then
    printf "%s" "--box '$1'"
  else
    printf "%s" "--agent '$2' --role '$3'"
  fi
}
# The vendor's own login instruction, for the by-hand step that replaced
# `crew auth`. Falls back to something honest rather than printing nothing.
login_hint() {
  local h
  h="$(sed -n 's/^AGENT_LOGIN_HINT=//p' "$(agent_conf "$1")" 2>/dev/null | tr -d '"')"
  printf '%s\n' "${h:-run the $1 CLI login}"
}

validate_profiles() {  # agent roles(csv)
  local r
  [ -f "$(agent_conf "$1")" ] || usage_error "unknown agent '$1' — see: crew profiles"
  # The role column is comma-joined (`builder,reviewer`): load_conf sources
  # every named profile in order, the host tick splits it the same way, and
  # the floor's editor writes it. Checked one name at a time — read whole, a
  # two-role line looked for roles/builder,reviewer.conf and usage_error
  # stopped `crew up` for the entire fleet (#763 round 3).
  [ -n "${2//,/}" ] || usage_error "no role named — see: crew profiles"
  for r in ${2//,/ }; do
    [ -f "$ROLES_DIR/$r.conf" ] || usage_error "unknown role '$r' — see: crew profiles"
  done
}

# Can THIS host's box size a clone? box 0.10.0 made --cpu/--memory/--disk ride
# a `--from` copy; every box before it rejected them outright (box#171, #607
# D5). Probed off the help text rather than compared against `box --version`,
# for the reason box_supports_force_down is: the question is what this binary
# does, and a version string is a proxy for it that a fork or a local build
# gets wrong. The needle is box's own sentence for the capability.
#
# `tr` first, because that sentence WRAPS in the help output — "A --from clone
# instead accepts the\nexplicit --cpu/--memory/--disk flags" — and a
# line-oriented match on it silently never fires, which fails safe here (the
# clone is merely unsized) and is still a wrong answer.
#
# Fails CLOSED on anything unexpected: no box, an error, a help text that does
# not say it. The cost of a false no is a clone at the source's size and a line
# saying so; the cost of a false yes is a `crew new` that dies on a roster line
# that worked yesterday, which is #590 all over again.
box_supports_clone_sizing() {
  local help
  help="$(box new --help 2>&1 | tr '\n' ' ' || true)"
  grep -qE -- '--from clone[^.]*accepts[^.]*--cpu' <<<"$help"
}

# box_size_fields NAME — what the instance actually carries, tab-separated as
# CPU, MEMORY, DISK. Three fields and not one string, because #607 D5 as
# amended is answered PER FIGURE: cpu, memory and disk land or fail
# independently now, so the reporter has to compare them one at a time.
#
# `box info --json` is a raw `incus list --format json` passthrough, and these
# are incus's own documented keys rather than a shape crew is guessing at:
# limits.cpu and limits.memory in the config, the root device's size beside
# them. Expanded first — the question is what the box will RUN with, and a
# limit set by a profile is as real as one stamped on the instance.
#
# A figure that does not read is "?" and never a plausible default. The shell
# defaults below are the second half of that: jq's `//` answers a key that is
# missing from a document, and `${cpu:-?}` answers a document that never
# arrived — no box, no daemon, unparseable output. The disk figure is genuinely
# absent on a container, whose root rides the storage pool, so "?" there is an
# answer and not a failure.
box_size_fields() { # NAME
  local raw cpu mem disk
  raw="$(box info "$1" --json 2>/dev/null \
    | jq -r 'if type == "array" then (.[0] // {}) else . end
             | (.expanded_config // .config // {}) as $c
             | (.expanded_devices // .devices // {}) as $d
             | [($c["limits.cpu"] // "?"),
                ($c["limits.memory"] // "?"),
                ((($d.root // {}).size) // "?")] | @tsv' 2>/dev/null \
    | head -1 | tr -d '\r' || true)"
  IFS=$'\t' read -r cpu mem disk <<<"$raw"
  printf '%s\t%s\t%s\n' "${cpu:-?}" "${mem:-?}" "${disk:-?}"
}

# size_verdict ASKED FIGURE READ WANT — one figure's answer, in the three words
# the note is allowed to say. ASKED is the space-fenced list of flags crew
# actually passed, so this never has to infer intent from an outcome.
#
#   NOT applied  — crew did not ask for it, or asked and the daemon reports
#                  something else
#   applied      — crew asked and the read-back agrees
#   unverified   — crew asked and the figure does not read back at all
#
# The middle case is deliberately biased: an incus that normalises a unit
# ("8GiB" stored as a byte count) would be reported NOT applied when it did
# apply. That is the safe direction and the note prints both figures beside the
# verdict, so an operator can see the disagreement — whereas the other error,
# claiming a landing crew never verified, is exactly the silence D5 forbids.
#
# The FIRST case reads the same way on a coincidence, and that is also
# deliberate: a gold snapshot already carrying the role's disk reports "disk
# NOT applied" beside two identical figures, because crew withheld --disk and
# so verified nothing. "applied" means crew asked and confirmed, never crew
# looked and liked what it saw — a snapshot that happens to agree today is one
# re-gold away from disagreeing, and the note that claimed it landed would not
# move. Both figures are on the line, so the coincidence is legible.
size_verdict() { # ASKED FIGURE READ WANT
  case "$1" in
    *" $2 "*) ;;
    *) printf 'NOT applied\n'; return ;;
  esac
  if [ "$3" = "$4" ]; then printf 'applied\n'
  elif [ "$3" = '?' ]; then printf 'unverified\n'
  else printf 'NOT applied\n'; fi
}

# clone_size_report NAME ROLE ASKED WANT_CPU WANT_MEM WANT_DISK WHY — the ONE
# line every `--from` clone owes its operator (#607 D5, amended by triage
# 2026-09-03 to be answered per figure).
#
# EVERY clone, not only the one that could not be sized: with --disk withheld
# on this path by construction (see create_box), even the best case is a
# PARTIAL landing, and "a partial landing is a legitimate outcome and must be
# said out loud" is the criterion's own wording. A branch that printed nothing
# because two of three figures rode would be the silent case in better clothes.
#
# The wanted figures are ARGUMENTS and not create_box's locals reached through
# bash's dynamic scope: this function is the thing #607 is about, and a caller
# that has to set three variables with the right names to use it is one rename
# away from reporting a size nobody asked for.
#
# THE RESIZE ROUTE NAMES ALL THREE FIGURES, including ones that landed. Memory
# is the reason #607 exists — codex-reviewer died with exit 137, not out of
# disk — so a route that skipped it left an operator following the line
# verbatim repairing the two figures that did not kill the box. It is also not
# a per-figure route: the verdicts are already on the line, and printing the
# whole route once is a command an operator can run against whatever they see
# there, rather than a second thing to reconcile with the first.
clone_size_report() { # NAME ROLE ASKED WANT_CPU WANT_MEM WANT_DISK WHY
  local name="$1" role="$2" asked=" $3 " want_cpu="$4" want_mem="$5" want_disk="$6" why="$7"
  local cpu mem disk
  IFS=$'\t' read -r cpu mem disk <<<"$(box_size_fields "$name")"
  echo "note: $name — cpu $(size_verdict "$asked" cpu "$cpu" "$want_cpu"), memory $(size_verdict "$asked" memory "$mem" "$want_mem"), disk $(size_verdict "$asked" disk "$disk" "$want_disk"); it carries $cpu cpu / $mem / $disk and the $role profile asks $want_cpu cpu / $want_mem / $want_disk. $why (resize: box incus $name -- config set {} limits.cpu $want_cpu, config set {} limits.memory $want_mem, and config device set {} root size=$want_disk with the box stopped first — box new --help says why)"
}

# create_box NAME AGENT ROLE [FROM] — infrastructure only, no engine.
create_box() {
  local name="$1" agent="$2" role="$3" from="${4:-}"
  local BOX_CPU="" BOX_MEMORY="" BOX_DISK=""
  # D2 (#589): an `armed` checkpoint is a CREDENTIAL AT REST, and it is not a
  # gold image. Cloning one mints a second box carrying the first box's gh
  # identity, its vendor login and its engine — the fleet's own #294 failure
  # arrived at from the other side, and it would arrive silently, because the
  # clone comes up working. Guarded HERE rather than in cmd_new so that every
  # route to a clone is covered: `crew new --from`, and a roster line whose
  # fourth column names one, which `create-all` and `up` both read.
  # The disk guard (#993): no new box while the pool is past its critical
  # mark — a clone is cheap on btrfs, but its first boot and fetch are not.
  disk_growth_gate "$name" "no box is created" >&2 || exit 1
  case "$from" in
    */"$RESET_LABEL")
      die "refusing to clone '$from': an $RESET_LABEL checkpoint contains ${from%%/*}'s live credentials and engine, so a box minted from it carries that box's identity. Gold images are the clone source (crew gold <box>)" ;;
  esac
  # Every role the line names, in its declared order — the order load_conf
  # sources them in on the box, so the size a two-role box is minted at is the
  # size its own conf will read (#763 round 3).
  local one_role
  for one_role in ${role//,/ }; do
    # shellcheck disable=SC1090
    source "$ROLES_DIR/$one_role.conf"
  done
  if [ -z "$BOX_CPU" ] || [ -z "$BOX_MEMORY" ] || [ -z "$BOX_DISK" ]; then
    die "role '$role' declares no BOX_CPU/BOX_MEMORY/BOX_DISK"
  fi
  # The line's own size, when it names one (#922), over the role's.
  local line_size line_resolved
  line_size="$(roster_size_of "$ROSTER" "$name")"
  if [ -n "$line_size" ]; then
    line_resolved="$(size_resolve "$line_size")" \
      || die "$name: the roster's size=$line_size is not a size (s, m, l, xl, or <cpu>/<memory>/<disk> like 6/12GiB/80GiB)"
    read -r BOX_CPU BOX_MEMORY BOX_DISK <<<"$line_resolved"
  fi
  # The pool keeps its reserve (#935): a disk it cannot hold with it is
  # refused before anything is minted. --force (crew new) mints anyway.
  local pt pu _pn free reserve want_disk
  read -r pt pu _pn <<<"$(host_pool_bytes)"
  if [ -n "$pt" ] && [ -n "$pu" ] && [ -z "$from" ]; then
    reserve="$(size_bytes "$(policy_value HOST_DISK_RESERVE)" 2>/dev/null || echo 0)"
    want_disk="$(size_bytes "$BOX_DISK" 2>/dev/null || echo 0)"
    free=$((pt - pu - reserve))
    if [ "$want_disk" -gt "$free" ]; then
      if [ "${CREW_DISK_FORCE:-0}" = 1 ]; then
        echo "  $name: a $BOX_DISK disk is past the pool's free $(size_human $((pt - pu))) less its $(policy_value HOST_DISK_RESERVE) reserve — minted anyway (--force)"
      else
        die "refusing to mint $name: a $BOX_DISK disk is past the pool's free $(size_human $((pt - pu))) less its $(policy_value HOST_DISK_RESERVE) reserve (host.conf HOST_DISK_RESERVE); nothing created — a smaller size= on its line, room on the pool, or crew new $name --force"
      fi
    fi
  fi
  # </dev/null on both: create_box runs inside the create-all and up roster
  # loops, which read from a FIFO any stdin-inheriting `box` call would drain
  # (#48). Neither form takes input — every argument is on the command line.
  #
  # THE CLONE PATH TAKES --cpu AND --memory AGAIN, AND NEVER --disk (#607 D5,
  # as amended by triage 2026-09-03). The refusal those flags were removed for
  # was real: `box new --from` used to reject all three outright, so every
  # roster line with a 4th-column gold snapshot died at `crew new` (#590). box
  # 0.10.0, tagged 2026-09-02, reverses that for cpu and memory — they ride the
  # copy, incus sizing the clone as it creates it, with no resize, no restart
  # and no step inside the guest (box#171).
  #
  # --disk IS NOT THE SAME FLAG AND IT IS THE ONE THAT CAN COST THE MINT.
  # `box new --help` states its precondition and bin/box:2179-2186 implements
  # it: --disk rides a copy only where the SOURCE has a root device of its own.
  # A container source takes a note and clones anyway; a VM whose root comes
  # from a profile — or a source box cannot read, which box treats as the same
  # answer — makes box refuse and die BEFORE `incus copy`, so nothing is
  # created at all. That is #590's outcome one layer further in, produced by
  # #607's own fix, and the ruling on this issue forbids it in as many words:
  # no branch may turn a roster line that mints today into one that does not.
  #
  # So crew does not ask. It is not that the question is hard — it is that crew
  # cannot ask it: box reads the source with `incus config show <srcref>`, and
  # crew's only window on the daemon is `box info --json`, an `incus list` over
  # INSTANCES, which cannot see the `<box>/<snapshot>` ref a 4th column holds.
  # A crew-side pre-flight would be a copy of another tool's precondition, read
  # off a different object, drifting the first time box edits it. The disk is
  # reported as not landing instead, with the route to resize it.
  #
  # PROBED, not version-compared, and the probe governs the two flags that do
  # ride: this host's box is whatever the operator installed, and passing them
  # to one that predates 0.10.0 re-breaks #590 for the same rosters. Same idiom
  # as box_supports_force_down. Either way the clone ends in ONE line saying
  # what landed and what did not — a builder minted from a reviewer-sized gold
  # comes up on the reviewer's disk regardless, and finding that out under load
  # is what the report exists to prevent.
  if [ -n "$from" ]; then
    if box_supports_clone_sizing; then
      echo "creating $name  (role=$role agent=$agent from=$from cpu=$BOX_CPU mem=$BOX_MEMORY)"
      box new --name "$name" --from "$from" \
        --cpu "$BOX_CPU" --memory "$BOX_MEMORY" </dev/null
      clone_size_report "$name" "$role" "cpu memory" \
        "$BOX_CPU" "$BOX_MEMORY" "$BOX_DISK" \
        "crew does not pass --disk on a copy: box serves it only from a source with a root device of its own and refuses before anything is created, so asking would trade this box for a clearer number (box#171)"
    else
      echo "creating $name  (role=$role agent=$agent from=$from)"
      box new --name "$name" --from "$from" </dev/null
      clone_size_report "$name" "$role" "" \
        "$BOX_CPU" "$BOX_MEMORY" "$BOX_DISK" \
        "this host's box predates $CREW_PLATFORM_BOX_MIN clone sizing and rejects the flags on a copy, so the clone carries $from's size"
    fi
  else
    # THE FRESH MINT IS NOT SPELLED HERE ANY MORE (#679 D9). It used to be
    # `box new --template "$agent-box"`, which box 0.10.0 refuses outright
    # (bin/box:2094-2096) while `crew down --force` has required box 0.10.0 or
    # later since it landed — so crew could not mint a box on the platform its
    # own floor requires. The replacement is a blank mint plus a rig bootstrap,
    # and drill/rehearsal.sh mints too, so the sequence lives in ONE writer that
    # both call rather than in two copies a human keeps agreeing.
    echo "creating $name  (role=$role agent=$agent cpu=$BOX_CPU mem=$BOX_MEMORY disk=$BOX_DISK user=$agent rig-role=$agent-box)"
    box_mint_fresh "$name" "$agent" "$BOX_CPU" "$BOX_MEMORY" "$BOX_DISK"
  fi
}

# box_agent NAME — the agent the box was ACTUALLY installed as, per the
# instance.conf install.sh wrote. Empty on an unhired box. Parsed rather than
# sourced: one string is not worth executing a config for.
#
# `|| true` is load-bearing, exactly as it is in box_state: under `set -o
# pipefail` this pipeline takes bxn's status, so an unreachable box made
# `actual="$(box_agent …)"` fail and `set -e` killed the whole status loop —
# after four of six rows, which is the same silent-truncation shape as #48.
box_agent() {
  bxn "$1" 'sed -n "s/^BOT_AGENT=//p" ~/duty/conf/instance.conf 2>/dev/null | head -1' 2>/dev/null \
    | tr -d '"'\''\r\n' || true
}

# The last command is the status source returns, under set -e (#1058).
:
