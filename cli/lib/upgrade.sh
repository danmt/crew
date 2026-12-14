# cli/lib/upgrade.sh — the host's installed versions (versions, use,
# uninstall), crew upgrade and gold, crew service and crew backup.
# Sourced by cli/crew; no module runs on its own (#1058).
# shellcheck shell=bash


# --- versioned host install -------------------------------------------------
install_root() {
  local versions_dir; versions_dir="$(dirname "$CREW_ROOT")"
  [ "$(basename "$versions_dir")" = versions ] || return 1
  dirname "$versions_dir"
}

link_target() {
  readlink -f "$1" 2>/dev/null ||
    readlink -m "$(dirname "$1")/$(readlink "$1" 2>/dev/null)" 2>/dev/null ||
    true
}

converge_crew_bin_links() {
  local install="$1" link target
  while IFS= read -r link; do
    [ -L "$link" ] || continue
    target="$(link_target "$link")"
    case "$target" in
      "$install"/*) ln -sfn "$install/current/cli/crew" "$link" ;;
    esac
  done < <(crew_bin_links | awk '!seen[$0]++')
}

cmd_versions() {
  max_args versions 0 "$@"
  local install current dir version_name marks
  install="$(install_root)" ||
    die "this crew runs from a working tree ($CREW_ROOT), not a versioned install — nothing to list."
  current="$(readlink -f "$install/current" 2>/dev/null || true)"
  echo "VERSIONS  ($install)"
  for dir in "$install"/versions/*/; do
    [ -d "$dir" ] || continue
    version_name="$(basename "$dir")"; marks=""
    [ "$(readlink -f "$dir")" = "$current" ] && marks=" (current)"
    [ "$(readlink -f "$dir")" = "$CREW_ROOT" ] && marks="$marks (running)"
    printf '  %s%s\n' "$version_name" "$marks"
  done
  echo
  echo "switch the default:  crew use <version>"
  echo "install another:     re-run install.sh (versions land side by side)"
}

cmd_use() {
  max_args use 1 "$@"
  [ "$#" -eq 1 ] || usage_error "usage: $(synopsis_of use)"
  local version_name="$1" install effective answer
  install="$(install_root)" ||
    die "this crew runs from a working tree ($CREW_ROOT), not a versioned install — nothing to switch."
  valid_version "$version_name" ||
    usage_error "not a sane version name: '$version_name' (see 'crew versions')"
  [ -d "$install/versions/$version_name" ] ||
    die "no such version: $version_name (see 'crew versions')"
  [ -w "$install" ] ||
    die "cannot write install root $install — a system crew install is root-owned; run 'crew use' as root"

  ln -sfn "versions/$version_name" "$install/current.new.$$"
  mv -Tf "$install/current.new.$$" "$install/current"
  converge_crew_bin_links "$install"

  effective="$(basename "$(readlink -f "$install/current" 2>/dev/null || true)")"
  [ "$effective" = "$version_name" ] ||
    die "the switch did not take — current resolves to '${effective:-nothing}', not $version_name"
  answer="$("$install/current/cli/crew" --version 2>&1 || true)"
  case "$answer" in
    "crew $version_name ("*) : ;;
    *) die "current/cli/crew answers '$answer', not version $version_name — the symlink chain is broken" ;;
  esac

  echo "crew: switched to $version_name (current -> versions/$version_name)"
  report_engine_skew "$version_name"
}

uninstall_confirm() {
  local question="$1" forced="$2" reply
  [ "$forced" -eq 1 ] && return 0
  [ -n "${CREW_YES:-}" ] && return 0
  [ -t 0 ] ||
    die "refusing to $question without --force (no terminal to confirm on; CREW_YES=1 also means yes)"
  printf 'crew: %s? [y/N] ' "$question"
  read -r reply || die "aborted."
  case "$reply" in y|Y|yes|YES|Yes) return 0 ;; *) die "aborted." ;; esac
}

live_floor_pids() {
  local floor="$1/fleet-floor/server/floor.py" cmdline argv
  for cmdline in /proc/[0-9]*/cmdline; do
    [ -r "$cmdline" ] || continue
    argv="$(tr '\0' ' ' <"$cmdline" 2>/dev/null || true)"
    case "$argv" in
      *"$floor"*) basename "$(dirname "$cmdline")" ;;
    esac
  done
}

cmd_uninstall() {
  local version_name="" all=0 force=0 arg install current link target leftover=""
  local hired="" floor_pids="" box_name engine
  local removal_targets=()
  for arg in "$@"; do
    case "$arg" in
      --all) all=1 ;;
      --force) force=1 ;;
      -*) usage_error "unknown option '$arg' (usage: $(synopsis_of uninstall))" ;;
      *) [ -z "$version_name" ] ||
           usage_error "usage: $(synopsis_of uninstall)"
         version_name="$arg" ;;
    esac
  done
  install="$(install_root)" ||
    die "this crew runs from a working tree ($CREW_ROOT), not a versioned install — nothing to uninstall."
  [ -w "$install" ] ||
    die "cannot write install root $install — a system crew install is root-owned; run 'crew uninstall' as root"

  if [ -n "$version_name" ] && [ "$all" -eq 0 ]; then
    valid_version "$version_name" ||
      usage_error "not a sane version name: '$version_name' (see 'crew versions')"
    [ -d "$install/versions/$version_name" ] ||
      die "no such version: $version_name (see 'crew versions')"
    current="$(basename "$(readlink -f "$install/current" 2>/dev/null || true)")"
    { [ -n "$current" ] && [ -d "$install/versions/$current" ]; } ||
      die "current is dangling — 'crew use <version>' to repair it before removing anything"
    [ "$version_name" != "$current" ] ||
      die "$version_name is the CURRENT version — 'crew use <other>' first"
    floor_pids="$(live_floor_pids "$install/versions/$version_name")"
    [ -z "$floor_pids" ] ||
      die "version $version_name has a live crew floor (PID(s): $(tr '\n' ' ' <<<"$floor_pids")) — stop that console before uninstalling its tree"
    uninstall_confirm "remove crew version $version_name from $install" "$force"
    rm -rf "$install/versions/$version_name" || true
    if [ -e "$install/versions/$version_name" ] || [ -L "$install/versions/$version_name" ]; then
      echo "crew: uninstall INCOMPLETE — still present: $install/versions/$version_name" >&2
      return 1
    fi
    echo "crew: removed version $version_name (the default stays $current)"
    return 0
  fi
  [ -z "$version_name" ] || usage_error "a version and --all together is ambiguous"
  [ "$all" -eq 1 ] || usage_error "usage: $(synopsis_of uninstall)"

  hired="$(hired_engine_versions)"
  if [ -n "$hired" ] && [ "$force" -eq 0 ] && [ -z "${CREW_YES:-}" ]; then
    {
      echo "crew: refusing to remove the console while hired boxes are running:"
      while IFS=$'\t' read -r box_name engine; do
        echo "crew:   · $box_name ($engine)"
      done <<<"$hired"
      echo "crew: cron is armed inside each box; the fleet keeps running autonomously,"
      echo "crew: unattended, while nothing remains to see, converge, or stop it."
      echo "crew: stop the fleet first with 'crew down', or use --force/CREW_YES=1"
      echo "crew: only if leaving it running unattended is deliberate."
      echo "crew: this removes the console only — box engines are untouched, and"
      echo "crew: 'crew status' is the visibility you are about to lose."
    } >&2
    return 1
  fi
  uninstall_confirm "remove the ENTIRE crew console at $install (every host version)" "$force"

  removal_targets+=("$install")
  while IFS= read -r link; do
    [ -L "$link" ] || continue
    target="$(link_target "$link")"
    case "$target" in "$install"/*) removal_targets+=("$link") ;; esac
  done < <(crew_bin_links | awk '!seen[$0]++')
  mapfile -t removal_targets < <(printf '%s\n' "${removal_targets[@]}" | awk '!seen[$0]++')
  for target in "${removal_targets[@]}"; do rm -rf "$target" || true; done
  for target in "${removal_targets[@]}"; do
    if [ -e "$target" ] || [ -L "$target" ]; then leftover="$leftover $target"; fi
  done
  if [ -n "$leftover" ]; then
    echo "crew: uninstall INCOMPLETE — still present:$leftover" >&2
    return 1
  fi
  echo "crew: uninstalled the host console; box engines were untouched."
}

# upgrade_back_to_sleep NAME — a box `crew upgrade` woke goes back to sleep
# the way the host tick puts one to sleep (#772): never mid-session, and only
# once the store holds its evidence. A box a duty took while it was up is left
# running, and the host tick stops it when it is idle — which is where it
# would have been left had the operator started it by hand.
upgrade_back_to_sleep() { # NAME
  local name="$1" pstate
  read -r pstate _ <<<"$(drain_probe "$name")"
  if [ "$pstate" != idle ]; then
    echo "  $name: a duty holds its lock ($pstate) — left running; the host tick stops it when it is idle"
    return 0
  fi
  # In a subshell: a drain that dies ends the drain, never the upgrade of the
  # members after this one.
  if ! ( CREW_DRAIN_HOLD=1 cmd_drain "$name" ) >/dev/null 2>&1; then
    echo "  $name: left running — its drain to the store failed, and a box whose evidence the store does not hold is not stopped"
    return 0
  fi
  if box down "$name" </dev/null; then
    sleep_note_stop "$name" 1
    echo "  $name: back to sleep (stopped, as it was before the upgrade)"
  else
    drain_hold_release "$name"
    echo "  $name: could not be put back to sleep (box down $name failed) — the host tick stops it when it is idle"
  fi
}

cmd_upgrade() {
  need_box
  local targets="" skipped="" target="" ref="HEAD" want force_arg=""
  while [ $# -gt 0 ]; do
    case "$1" in
      --all)
        [ -z "$target" ] || usage_error "usage: $(synopsis_of upgrade)"
        target="--all"; shift ;;
      --ref) need_value "$@"; ref="$2"; shift 2 ;;
      # The override for install.sh's refusal to overwrite a MODIFIED engine
      # (#159). Nothing else consults it: the check is in the installer, where
      # the overwrite happens, so this only has to reach it.
      --force) force_arg="--force"; shift ;;
      --*) usage_error "unknown argument '$1' (usage: $(synopsis_of upgrade))" ;;
      *)
        [ -z "$target" ] || usage_error "usage: $(synopsis_of upgrade)"
        target="$1"; shift ;;
    esac
  done
  resolve_engine "$ref"
  want="$ENGINE_VERSION"
  case "$target" in
    --all)
      # The ROSTER, not every box on the host. `crew up` already leaves
      # off-roster boxes alone and says so; this verb reaching them meant a
      # disarmed box carrying a real identity and a production registry --
      # a drill box between runs, say -- could be armed by routine
      # maintenance (#37). Naming a box explicitly is still allowed: that is
      # a deliberate act on a known target, which `--all` is not.
      targets="$(comm -12 <(roster_names | sort) <(box_names | sort))"
      skipped="$(comm -23 <(box_names | sort) <(roster_names | sort))"
      ;;
    "")    usage_error "usage: $(synopsis_of upgrade)" ;;
    *)     targets="$target" ;;
  esac
  # After the target `case`, so `crew upgrade` with no target still earns its
  # invocation-fault 2 rather than this world-fault 1.
  require_operator_config "crew upgrade"
  local b armed flags line agent role identity_args registry_arg woken
  local ready_s="${HOST_TICK_READY_S:-180}"
  registry_arg="$(registry_install_arg)"
  for b in $targets; do
    echo "== upgrading $b"
    # In 0.1.4 a sleeping box is the ordinary state of a member — the host
    # tick stops the idle ones — so a stopped box is woken for its upgrade and
    # put back to sleep after it, its pause and its armed state untouched
    # (operator ruling on #772). The upgrade used to meet a stopped box with
    # the first `box exec`'s raw "Instance is not running" and call it FAILED.
    woken=0
    if [ "$(box_state "$b")" = stopped ]; then
      # The disk guard (#993): a stopped box is not woken past the critical mark.
      if ! disk_growth_gate "$b" "it is not woken for the upgrade"; then
        echo "  upgrade SKIPPED on $b — upgrade it once the pool is back under: crew upgrade $b"
        continue
      fi
      # A deep sleeper (#993) is not woken for an upgrade: it sleeps on, and
      # is upgraded once crew start or the tick has woken it.
      if ! sleep_start_refusal "$b" "it is not woken for the upgrade"; then
        echo "  upgrade SKIPPED on $b — upgrade it once it is awake: crew upgrade $b"
        continue
      fi
      echo "  $b: stopped — woken for the upgrade, and put back to sleep after it"
      if ! box start "$b" </dev/null; then
        echo "  upgrade FAILED on $b — it is stopped and could not be started (box start $b)"
        continue
      fi
      woken=1
      if ! tick_box_ready "$b" "$ready_s"; then
        echo "  upgrade FAILED on $b — started, but its guest did not answer within ${ready_s}s"
        upgrade_back_to_sleep "$b"
        continue
      fi
    fi
    if [[ "$want" == *-dev* ]]; then
      echo "$b: crew@$want is a development tree — upgrade re-bakes unconditionally"
    fi
    # Preserve the box's armed state instead of asserting one. An upgrade
    # that arms a box nobody armed is a behaviour change wearing the
    # clothes of a version bump.
    if bxn "$b" 'crontab -l 2>/dev/null | grep -qE "^[^#].*tick\.sh"' 2>/dev/null; then
      armed=1; flags="--arm-cron"
    else
      armed=0; flags=""
    fi
    # Woken for the upgrade and owing a re-stage (#1028 r8 K): its crontab
    # commented while it is up — it is read armed or not first, above — and
    # left so after the install; the gate at its next start re-stages it and
    # makes it live again.
    local owed_paused=0
    if [ "$woken" -eq 1 ] && restage_owed "$b"; then
      bxn "$b" "$(host_pause_sh)" >/dev/null 2>&1 || true
      owed_paused=1
    fi
    line="$(roster_line "$b")"
    if [ -n "$line" ]; then
      read -r agent role _ <<<"$line"
      identity_args="$(install_identity_args "$b" "$agent" "$role")"
    else
      # An explicitly named off-roster box keeps its existing instance config.
      identity_args=""
    fi
    # D5's mark, BEFORE the upgrade that invalidates the checkpoint (#589). An
    # `armed` checkpoint cut before this moment restores an OLDER engine than
    # the box is hired at, and an unattended reset would perform that downgrade
    # with nothing red anywhere. Marking first makes the fact durable: a mark
    # that could not be written stops the upgrade instead of leaving a box whose
    # checkpoint lies about it. It can still not take the loop down — one box
    # refuses, the rest carry on.
    if ! checkpoint_stale_gate "$b" "$want"; then
      echo "  upgrade REFUSED on $b — its engine is unchanged"
      [ "$woken" -eq 0 ] || upgrade_back_to_sleep "$b"
      continue
    fi
    if ! stage_engine "$b" ||
       ! stage_fleet_definition "$b" ||
       ! install_staged_engine "$b" "$identity_args $registry_arg $flags $force_arg"; then
      cleanup_staged_engine "$b"
      echo "  upgrade FAILED on $b"
      # The chosen residual of marking first: the checkpoint now reads stale
      # for an engine move that did not happen, so a reset will refuse this
      # box. Said here rather than left to be met weeks later at the reset.
      if [ -f "$(checkpoint_file "$b")" ]; then
        echo "  note: $b's $RESET_LABEL checkpoint was already marked stale for crew@$want and stays marked; a reset REFUSES this box until it is re-cut with: crew reset --cut $b"
      fi
    fi
    # An `if`, not `[ … ] && echo`: as the loop body's last statement that
    # form returns 1 whenever the box WAS armed, and `set -e` would end the
    # loop after one box. Same shape as #25/#30.
    if [ "$armed" -eq 0 ]; then
      echo "  note: $b was NOT cron-armed; left disarmed (arm it with: crew hire $b)"
    fi
    [ "$owed_paused" -eq 0 ] || bxn "$b" "$(host_pause_sh)" >/dev/null 2>&1 || true
    [ "$woken" -eq 0 ] || upgrade_back_to_sleep "$b"
  done
  if [ -n "$skipped" ]; then
    echo
    echo "boxes on this host but not in the roster (left alone):"
    # shellcheck disable=SC2086  # splitting the name list is the point
    printf '%s\n' $skipped | off_roster_lines
  fi
}

cmd_gold() {
  max_args gold 2 "$@"
  need_box
  local name="${1:-}" force="${2:-}"
  [ -n "$name" ] || usage_error "usage: crew gold <box> [--force]"
  require_operator_config "crew gold"
  # Both checks below ask the box itself, so a stopped box answers neither —
  # said as that, rather than as unreadable credentials whose way out is
  # --force, which would skip the gh check too (round 15).
  [ "$(box_state "$name")" = running ] || die "$name is not running — start it first (box start $name): a gold is checked for credentials on the live box"
  # Gold images are the bake cache and must carry ZERO credentials — cut
  # them pre-auth. A logged-in box is refused.
  if bxn "$name" 'gh auth status >/dev/null 2>&1' 2>/dev/null; then
    [ "$force" = "--force" ] || die "$name has live gh credentials — golds are cut PRE-login (--force to override)"
  fi
  # ...and any credential the host can set (#765, round 10): an agent's env
  # kind or login file is a credential before gh is, and the carry's own
  # export is the one list of where they live.
  # Only a clean `CREDS1 - -` is "none" (round 14): a credentials.env that
  # does not read, or a box that answers nothing, is not a gold's to judge.
  case "$(credentials_line "$name")" in
    "CREDS1 - -") ;;
    "CREDS1 "*) [ "$force" = "--force" ] || die "$name holds credentials (an agent login or ~/.config/crew/credentials.env) — golds are cut PRE-login (--force to override)" ;;
    *) [ "$force" = "--force" ] || die "$name: could not tell whether it holds credentials (its credentials could not be read) — golds are cut PRE-login (--force to override)" ;;
  esac
  local stamp ver
  stamp="$(hired_at "$name")"
  stamp="${stamp:-crew@unknown}"
  ver="$(stamp_version "$stamp" 2>/dev/null || echo unknown)"
  ver="${ver//[^A-Za-z0-9_.-]/-}"
  # The disk guard (#993): no snapshot past the pool's critical mark, and a
  # trim first so the gold does not pin blocks the guest already freed.
  disk_snapshot_gate "$name" >&2 || exit 1
  disk_trim_before_snapshot "$name"
  box snapshot "$name" "gold-crew-$ver"
  echo "gold cut: $name @ $stamp"
}

cmd_service() {
  local sub="${1:-}"
  [ "$#" -eq 0 ] || shift
  case "$sub" in
    setup) service_setup "$@" ;;
    check) service_check "$@" ;;
    teardown) service_teardown "$@" ;;
    *) usage_error "usage: $(synopsis_of service)" ;;
  esac
}

# crew backup — off-host backups with restic (#984); the verbs live in
# shared/lib/host/backup.sh.
cmd_backup() {
  local sub="${1:-}" to="" snap="" host="" json=0
  [ "$#" -eq 0 ] || shift
  command -v python3 >/dev/null 2>&1 || die "python3 is required for 'crew backup'"
  case "$sub" in
    run|prune|check|snapshots)
      [ "$#" -eq 0 ] || usage_error "usage: $(synopsis_of backup)"
      backup_needs_root "$sub"
      command -v jq >/dev/null 2>&1 || die "jq is required for 'crew backup'"
      "backup_$sub" ;;
    restore)
      while [ "$#" -gt 0 ]; do
        case "$1" in
          --to) need_value "$@"; to="$2"; shift 2 ;;
          --snapshot) need_value "$@"; snap="$2"; shift 2 ;;
          --host) need_value "$@"; host="$2"; shift 2 ;;
          *) usage_error "unknown argument '$1' (usage: $(synopsis_of backup))" ;;
        esac
      done
      [ -n "$to" ] || usage_error "backup restore needs --to <dir> (usage: $(synopsis_of backup))"
      case "$snap" in -*) usage_error "--snapshot takes a snapshot id" ;; esac
      case "$host" in -*) usage_error "--host takes a host name" ;; esac
      [ -z "$snap" ] || [ -z "$host" ] || usage_error "backup restore: --snapshot names one snapshot already; --host is for the latest"
      backup_needs_root restore
      command -v jq >/dev/null 2>&1 || die "jq is required for 'crew backup'"
      backup_restore "$to" "$snap" "$host" ;;
    status)
      case "${1:-}" in '') ;; --json) json=1 ;; *) usage_error "usage: $(synopsis_of backup)" ;; esac
      [ "$#" -le 1 ] || usage_error "usage: $(synopsis_of backup)"
      if [ "$json" -eq 1 ]; then backup_py status --state "$HOST_STATE_DIR" --json
      else backup_py status --state "$HOST_STATE_DIR"; fi ;;
    *) usage_error "usage: $(synopsis_of backup)" ;;
  esac
}

# The last command is the status source returns, under set -e (#1058).
:
