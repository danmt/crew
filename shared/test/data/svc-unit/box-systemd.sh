# shellcheck shell=bash
# shared/test/data/svc-unit/box-systemd.sh — a service box's systemd, and the
# root helper's unit steps, for the role-service suites' box shims (#1040):
# mechanic-service.sh and sentinel-service.sh. A shim sources it and hands it
# what `box exec BOX --` would run:
#
#     su_exec BOX ARGV...      (99: none of its own; else the command's rc)
#     su_install BOX           the install's `crew-service-root.sh install-unit`
#     su_reboot BOX            the box restarts: every run gone, /run emptied,
#                              a new boot id
#
# It runs nothing of a box's: it keeps, under $SU_STATE/box.<BOX>/,
#   etc/crew-svc@.service            what install-unit put (the tree's own)
#   etc/crew-svc@<role>.service.d/   the drop-ins `unit` wrote, rendered by
#                                    services.sh exactly as the helper renders
#                                    them (service_unit_limits, service_unit_wake)
#   boot                             the box's boot id
#   run.<role>                       the last run: "<phase> <SERVICE_RESULT>
#                                    <EXIT_CODE> <EXIT_STATUS> <invocation> <hold>"
#   ended.<role>                     /run/crew-svc/<role>.ended: what the
#                                    template's ExecStopPost= (`ended`) keeps
#                                    once the run ended — gone at a reboot,
#                                    cleared by `unit`
#   starts                           each run started: "<role> User=<user>
#                                    <ExecStart as systemd would run it>", read
#                                    from the installed template and wake.conf
# and answers `systemctl start --no-block|stop|show|cat`, `journalctl` and the
# helper's `unit` and `result` from it, as systemd does:
#   - a start while a run is in flight joins it (nothing new runs);
#   - a stop ends a run in flight (queued or running) by SIGTERM, as
#     Result=signal (each stop is kept in `stops`, by role);
#   - a start job queued is `Job=` with ActiveState still inactive (the first
#     `show` after a start with SU_QUEUED), then the run is activating (with
#     its job) until it ends;
#   - an ended run that succeeded is collected: `show` reads exactly as a
#     unit that never ran (inactive, Result=success); a failed one stays
#     loaded, failed, with its Result= until the next start;
#   - Result= and status pairs systemd never gives are refused (rc 70, said),
#     so no test rests on one.
# A run's end is fixed at its start, by the environment the tick ran with:
#   SU_RESULT (success), SU_STATUS     $SERVICE_RESULT, and the exit status
#                                      (exit-code: 1-255) or the signal number
#                                      (signal, core-dump: 1-64); timeout and
#                                      oom-kill take none (TERM, KILL)
#   SU_QUEUED                          its start job is first seen queued
#   SU_HOLD                            it stays activating until
#                                      $SU_STATE/wake.release
#   SU_START_FAIL                      systemd refuses the start
#   SU_SHOW_FAIL                       the box does not answer `show`
#   SU_UNIT_RC                         `unit` ends with this rc, said
# SU_TREE is the crew tree (the template and services.sh are read from it).

su_dir() { printf '%s/box.%s\n' "$SU_STATE" "$1"; }

su_install() {
  local d; d="$(su_dir "$1")/etc"
  mkdir -p "$d" && cp "$SU_TREE/shared/conf/systemd/crew-svc@.service" "$d/"
}

su_boot() { # D — the box's boot id
  [ -s "$1/boot" ] || echo 00000000-0000-4000-8000-000000000001 >"$1/boot"
  cat "$1/boot"
}

su_reboot() {
  local d n; d="$(su_dir "$1")"; mkdir -p "$d"
  n="$(cat "$d/boot.n" 2>/dev/null || echo 1)"; n=$((n + 1)); echo "$n" >"$d/boot.n"
  printf '00000000-0000-4000-8000-%012d\n' "$n" >"$d/boot"
  rm -f "$d"/run.* "$d"/ended.*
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

# su_ending RESULT STATUS — "$EXIT_CODE $EXIT_STATUS" systemd gives with
# that $SERVICE_RESULT, or 1 (said) for a pair it never gives.
su_ending() {
  local r="$1" st="$2"
  case "$r" in
    success) [ -z "$st" ] || [ "$st" = 0 ] || return 1; echo "exited 0" ;;
    exit-code) [[ "$st" =~ ^[1-9][0-9]{0,2}$ ]] && [ "$st" -le 255 ] || return 1; echo "exited $st" ;;
    signal|core-dump)
      [[ "$st" =~ ^[1-9][0-9]?$ ]] && [ "$st" -le 64 ] || return 1
      echo "$([ "$r" = signal ] && echo killed || echo dumped) $(kill -l "$st")" ;;
    timeout) [ -z "$st" ] || [ "$st" = 15 ] || return 1; echo "killed TERM" ;;
    oom-kill) [ -z "$st" ] || [ "$st" = 9 ] || return 1; echo "killed KILL" ;;
    *) return 1 ;;
  esac
}

# su_advance D ROLE — the run's phase, moved on as time would: a queued job
# starts (and ends no sooner than the next look); a running one ends, a held
# one once released. An ended run leaves its record.
su_advance() {
  local d="$1" role="$2" ph res code st inv hold
  read -r ph res code st inv hold 2>/dev/null <"$d/run.$role" || return 1
  case "$ph" in
    queued) # Its job starts: running from now on, ended no sooner than the next look.
      printf 'active %s %s %s %s %s\n' "$res" "$code" "$st" "$inv" "$hold" >"$d/run.$role"; return 0 ;;
    active) ;;
    *) return 0 ;;
  esac
  if [ "$hold" != hold ] || [ -e "$SU_STATE/wake.release" ]; then
    ph="done"; printf '%s %s %s %s\n' "$res" "$code" "$st" "$inv" >"$d/ended.$role"
  fi
  printf '%s %s %s %s %s %s\n' "$ph" "$res" "$code" "$st" "$inv" "$hold" >"$d/run.$role"
}

su_exec() {
  local box="$1" d role unit u ph res code st inv hold ending n
  shift
  d="$(su_dir "$box")"; mkdir -p "$d"
  if [ "${1:-}" = /usr/bin/env ] && [ "${2:-}" = -i ]; then shift 2; [[ "${1:-}" != PATH=* ]] || shift; fi
  case "${1:-}" in
    */crew-service-root.sh)
      case "${2:-}" in
        unit)
          role="$3"; shift 4
          if [ -n "${SU_UNIT_RC:-}" ]; then echo "crew-service-root: rc $SU_UNIT_RC (the suite's)" >&2; return "$SU_UNIT_RC"; fi
          if ! cmp -s "$SU_TREE/shared/conf/systemd/crew-svc@.service" "$d/etc/crew-svc@.service"; then
            echo "crew-service-root: /etc/systemd/system/crew-svc@.service is not installed, or is not this tree's: crew $role init --service installs it" >&2
            return 4
          fi
          mkdir -p "$d/etc/crew-svc@$role.service.d"
          # shellcheck disable=SC2016  # the inner script's own expansions
          bash -c '. "$1/shared/lib/services.sh"; o="$2"; shift 2
            service_unit_limits "$1" "$2" "$3" "$4" >"$o/limits.conf.new" && shift 4 && service_unit_wake "$@" >"$o/wake.conf.new" \
              && mv -f "$o/limits.conf.new" "$o/limits.conf" && mv -f "$o/wake.conf.new" "$o/wake.conf"' \
            _ "$SU_TREE" "$d/etc/crew-svc@$role.service.d" "$@" || { rm -f "$d/etc/crew-svc@$role.service.d"/*.new; return 3; }
          rm -f "$d/ended.$role"
          echo "crew-service-root: crew-svc@$role.service ready boot=$(su_boot "$d")"; return 0 ;;
        result)
          echo "boot=$(su_boot "$d")"
          echo "ended=$(cat "$d/ended.$3" 2>/dev/null)"; return 0 ;;
        *) return 99 ;;
      esac ;;
    systemctl)
      shift
      unit="${*: -1}"; role="${unit#crew-svc@}"; role="${role%.service}"
      case "${1:-}" in
        start)
          [ "${2:-}" = --no-block ] || { echo "the suite's systemd takes start --no-block only" >&2; return 2; }
          if [ -n "${SU_START_FAIL:-}" ]; then echo "Failed to start $unit: Unit $unit has a bad unit file setting." >&2; return 1; fi
          [ -f "$d/etc/crew-svc@.service" ] || { echo "Failed to start $unit: Unit $unit not found." >&2; return 5; }
          # A run in flight (as time has moved it on): the start joins its job.
          su_advance "$d" "$role"
          if read -r ph _ <"$d/run.$role" 2>/dev/null && [ "$ph" != "done" ]; then return 0; fi
          if ! ending="$(su_ending "${SU_RESULT:-success}" "${SU_STATUS:-}")"; then
            echo "the suite's systemd never ends a run Result=${SU_RESULT:-success} with status '${SU_STATUS:-}' — fix the test" >&2; return 70
          fi
          n="$(cat "$d/inv.n" 2>/dev/null || echo 0)"; n=$((n + 1)); echo "$n" >"$d/inv.n"
          inv="$(printf '%032x' "$n")"
          ph="done"; [ -z "${SU_HOLD:-}" ] || ph=active; [ -z "${SU_QUEUED:-}" ] || ph=queued
          printf '%s %s %s %s %s\n' "$ph" "${SU_RESULT:-success}" "$ending" "$inv" "$([ -z "${SU_HOLD:-}" ] || echo hold)" >"$d/run.$role"
          [ "$ph" != "done" ] || printf '%s %s %s\n' "${SU_RESULT:-success}" "$ending" "$inv" >"$d/ended.$role"
          printf '%s %s\n' "$role" "$(su_execstart "$d" "$role")" >>"$d/starts"
          return 0 ;;
        stop)
          echo "$role" >>"$d/stops"
          if read -r ph res code st inv hold 2>/dev/null <"$d/run.$role" && [ "$ph" != "done" ]; then
            printf 'done signal killed TERM %s\n' "$inv" >"$d/run.$role"
            printf 'signal killed TERM %s\n' "$inv" >"$d/ended.$role"
          fi
          return 0 ;;
        show)
          [ -z "${SU_SHOW_FAIL:-}" ] || return 1
          if [ ! -f "$d/etc/crew-svc@.service" ]; then
            printf 'LoadState=not-found\nActiveState=inactive\nJob=\nResult=success\nExecMainStatus=0\n'; return 0
          fi
          if ! read -r ph res code st inv hold 2>/dev/null <"$d/run.$role"; then
            printf 'LoadState=loaded\nActiveState=inactive\nJob=\nResult=success\nExecMainStatus=0\n'; return 0
          fi
          if [ "$ph" = queued ]; then
            su_advance "$d" "$role"
            printf 'LoadState=loaded\nActiveState=inactive\nJob=42\nResult=success\nExecMainStatus=0\n'; return 0
          fi
          su_advance "$d" "$role"; read -r ph res code st inv hold <"$d/run.$role"
          if [ "$ph" = active ]; then
            printf 'LoadState=loaded\nActiveState=activating\nJob=42\nResult=success\nExecMainStatus=0\n'
          elif [ "$res" = success ]; then
            printf 'LoadState=loaded\nActiveState=inactive\nJob=\nResult=success\nExecMainStatus=0\n'
          else
            [[ "$st" =~ ^[0-9]+$ ]] || st="$(kill -l "$st")"
            printf 'LoadState=loaded\nActiveState=failed\nJob=\nResult=%s\nExecMainStatus=%s\n' "$res" "$st"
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
      # By the run's invocation (its own lines), else by unit since its start.
      inv="$(sed -n 's/.*_SYSTEMD_INVOCATION_ID=\([0-9a-f]*\).*/\1/p' <<<"$*")"
      for u in "$d"/run.*; do
        [ -f "$u" ] || continue
        read -r ph res code st n hold <"$u"
        if [ -n "$inv" ] && [ "$n" = "$inv" ]; then role="${u##*/run.}"; break; fi
      done
      [ -n "$inv" ] || { unit="$(sed -n 's/.*-u \([^ ]*\).*/\1/p' <<<"$*")"; role="${unit#crew-svc@}"; role="${role%.service}"; }
      read -r ph res code st _ <"$d/run.${role:-none}" 2>/dev/null
      echo "crew-service-wake: ${role:-?} (host) on claude — ${code:-exited} ${st:-0}, 0 message(s) for the engine${inv:+ (invocation $inv)}"
      return 0 ;;
  esac
  return 99
}
