# shellcheck shell=bash
# shared/test/data/svc-unit/box-systemd.sh — a service box's systemd, and the
# root helper's unit steps, for the role-service suites' box shims (#1040):
# mechanic-service.sh and sentinel-service.sh. A shim sources it and hands it
# what `box exec BOX --` would run:
#
#     su_exec BOX ARGV...      (99: none of its own; else the command's rc)
#     su_install BOX           the install's `crew-service-root.sh install-unit`
#
# It runs nothing of a box's: it keeps, under $SU_STATE/box.<BOX>/,
#   etc/crew-svc@.service            what install-unit put (the tree's own)
#   etc/crew-svc@<role>.service.d/   the drop-ins `unit` wrote, rendered by
#                                    services.sh exactly as the helper renders
#                                    them (service_unit_limits, service_unit_wake)
#   run.<role>                       the last run: "<Result> <ExecMainStatus> [hold]"
#   starts                           each start: "<role> User=<user> <ExecStart
#                                    as systemd would run it>", read from the
#                                    installed template and wake.conf
# and answers `systemctl start --no-block|show|cat` and `journalctl` from it.
# A run's end is fixed at its start, by the environment the tick ran with:
#   SU_RESULT (success), SU_STATUS (0)  its Result= and ExecMainStatus=
#   SU_HOLD                             it stays activating (a start job on
#                                       record) until $SU_STATE/wake.release
#   SU_START_FAIL                       systemd refuses the start
#   SU_SHOW_FAIL                        the box does not answer `show`
#   SU_UNIT_RC                          `unit` ends with this rc, said
# SU_TREE is the crew tree (the template and services.sh are read from it).

su_dir() { printf '%s/box.%s\n' "$SU_STATE" "$1"; }

su_install() {
  local d; d="$(su_dir "$1")/etc"
  mkdir -p "$d" && cp "$SU_TREE/shared/conf/systemd/crew-svc@.service" "$d/"
}

# su_execstart D ROLE — the run's user and argv, as systemd runs the
# installed template with ROLE's wake.conf: %i and $CREW_SVC_WAKE_ARGS expanded.
su_execstart() {
  local t="$1/etc/crew-svc@.service" args user line
  args="$(sed -n 's/^Environment="CREW_SVC_WAKE_ARGS=\(.*\)"$/\1/p' "$1/etc/crew-svc@$2.service.d/wake.conf" 2>/dev/null)"
  user="$(sed -n 's/^User=//p' "$t" | sed "s/%i/$2/g")"
  line="$(sed -n 's/^ExecStart=//p' "$t" | sed "s/%i/$2/g")"
  line="${line//\$CREW_SVC_WAKE_ARGS/$args}"
  printf 'User=%s %s\n' "$user" "$(tr -s ' ' <<<"$line" | sed 's/ $//')"
}

su_exec() {
  local box="$1" d role unit u st res hold
  shift
  d="$(su_dir "$box")"; mkdir -p "$d"
  if [ "${1:-}" = /usr/bin/env ] && [ "${2:-}" = -i ]; then shift 2; [[ "${1:-}" != PATH=* ]] || shift; fi
  case "${1:-}" in
    */crew-service-root.sh)
      [ "${2:-}" = unit ] || return 99
      role="$3"; shift 4
      if [ -n "${SU_UNIT_RC:-}" ]; then echo "crew-service-root: rc $SU_UNIT_RC (the suite's)" >&2; return "$SU_UNIT_RC"; fi
      if ! cmp -s "$SU_TREE/shared/conf/systemd/crew-svc@.service" "$d/etc/crew-svc@.service"; then
        echo "crew-service-root: /etc/systemd/system/crew-svc@.service is not installed, or is not this tree's: crew $role init --service installs it" >&2
        return 4
      fi
      mkdir -p "$d/etc/crew-svc@$role.service.d"
      # shellcheck disable=SC2016  # the inner script's own expansions
      bash -c '. "$1/shared/lib/services.sh"; o="$2"; shift 2
        service_unit_limits "$1" "$2" "$3" "$4" >"$o/limits.conf" && shift 4 && service_unit_wake "$@" >"$o/wake.conf"' \
        _ "$SU_TREE" "$d/etc/crew-svc@$role.service.d" "$@" || return 2
      echo "crew-service-root: crew-svc@$role.service ready"; return 0 ;;
    systemctl)
      shift
      unit="${*: -1}"; role="${unit#crew-svc@}"; role="${role%.service}"
      case "${1:-}" in
        start)
          [ "${2:-}" = --no-block ] || { echo "the suite's systemd takes start --no-block only" >&2; return 2; }
          if [ -n "${SU_START_FAIL:-}" ]; then echo "Failed to start $unit: Unit $unit has a bad unit file setting." >&2; return 1; fi
          [ -f "$d/etc/crew-svc@.service" ] || { echo "Failed to start $unit: Unit $unit not found." >&2; return 5; }
          printf '%s %s %s\n' "${SU_RESULT:-success}" "${SU_STATUS:-0}" "$([ -z "${SU_HOLD:-}" ] || echo hold)" >"$d/run.$role"
          printf '%s %s\n' "$role" "$(su_execstart "$d" "$role")" >>"$d/starts"
          return 0 ;;
        show)
          [ -z "${SU_SHOW_FAIL:-}" ] || return 1
          if [ ! -f "$d/etc/crew-svc@.service" ]; then
            printf 'LoadState=not-found\nActiveState=inactive\nResult=success\nExecMainStatus=0\n'; return 0
          fi
          if ! read -r res st hold <"$d/run.$role" 2>/dev/null; then
            printf 'LoadState=loaded\nActiveState=inactive\nResult=success\nExecMainStatus=0\n'; return 0
          fi
          if [ "$hold" = hold ] && [ ! -e "$SU_STATE/wake.release" ]; then
            printf 'LoadState=loaded\nActiveState=activating\nJob=42\nResult=success\nExecMainStatus=0\n'
          elif [ "$res" = success ]; then
            printf 'LoadState=loaded\nActiveState=inactive\nResult=success\nExecMainStatus=0\n'
          else
            printf 'LoadState=loaded\nActiveState=failed\nResult=%s\nExecMainStatus=%s\n' "$res" "$st"
          fi
          return 0 ;;
        cat)
          [ -f "$d/etc/crew-svc@.service" ] || { echo "No files found for $unit." >&2; return 1; }
          echo "# /etc/systemd/system/crew-svc@.service"; cat "$d/etc/crew-svc@.service"
          for u in "$d/etc/crew-svc@$role.service.d"/*.conf; do
            [ -f "$u" ] || continue
            printf '\n# /etc/systemd/system/crew-svc@%s.service.d/%s\n' "$role" "${u##*/}"; cat "$u"
          done
          return 0 ;;
        *) return 0 ;;
      esac ;;
    journalctl)
      unit="$(sed -n 's/.*-u \([^ ]*\).*/\1/p' <<<"$*")"; role="${unit#crew-svc@}"; role="${role%.service}"
      read -r res st _ <"$d/run.$role" 2>/dev/null
      echo "crew-service-wake: $role (host) on claude — rc ${st:-0}, 0 message(s) for the engine"
      return 0 ;;
  esac
  return 99
}
