#!/bin/bash -p
# crew-service-root.sh — what the host does AS ROOT in a role service's box
# (#994 part 2, PR B): provision the role's user and folder, stage a file
# into that folder, and install and ready the unit its runs are (#1040).
# Nothing else.
#
#   crew-service-root.sh provision <role> <fleet>
#   crew-service-root.sh stage <role> <fleet> <agent|credential|diagnoses.json|findings.json|planner.json>   (the file on stdin;
#                                                 the input only the role's own: services.sh service_input)
#   crew-service-root.sh install-unit
#   crew-service-root.sh unit <role> host <MemoryHigh> <MemoryMax> <CPUWeight> <deadline s> [wake args…]
#   crew-service-root.sh ended <role>          (the unit's ExecStopPost=, as root)
#   crew-service-root.sh result <role>
#
# THE UNIT (#1040). install-unit puts this tree's template,
# shared/conf/systemd/crew-svc@.service, at /etc/systemd/system (root's, 0644)
# and reloads systemd. `unit` readies one role's run, before every run: the
# template must be the one this tree holds (else exit 4: `crew <role> init
# --service` installs it), the instance's drop-ins are written from the
# arguments — limits.conf (the limits and TimeoutStartSec=, the deadline) and
# wake.conf (CREW_SVC_WAKE_ARGS, the wake's own arguments), rendered and
# checked by services.sh (service_unit_limits, service_unit_wake) — only when
# they change (systemd reloaded then, or when it says it needs one), a failed
# last run reset, and the last run's ending forgotten; it prints the box's
# boot id, which the host keeps with the run.
#
# HOW A RUN ENDED is written by the run itself, as root, once it has ended,
# whatever ended it: the template's ExecStopPost=+ runs `ended <role>`, which
# keeps systemd's own word for it ($SERVICE_RESULT, $EXIT_CODE, $EXIT_STATUS,
# $INVOCATION_ID) in /run/crew-svc/<role>.ended, root's alone. `result
# <role>` reads it back with the boot id. /run is the box's memory: a run a
# restart cut off leaves no ending, nor does one that never ran, and the host
# counts either as an interrupted wake — never as the success an unloaded
# unit's `systemctl show` reads as.
#
# The host runs it directly, from a clean environment, through the box's root
# door — never through a shell, never with the host's environment:
#
#   box exec BOX -- /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin \
#     /opt/crew/shared/bin/crew-service-root.sh stage mechanic host diagnoses.json <file
#
# It is installed with the rest of crew's files at /opt/crew, root's and not
# group- or other-writable (crew mechanic init --service), and it reads only
# shared/lib/services.sh beside it, which the same install made. The
# provisioning and the staging are services.sh's own: no symlink followed, a
# folder of root's the role may read and never change, a staged file written
# whole (a temp file in that folder, renamed over the old one), 0640.
#
# Exit: 0 done; 2 usage — for `unit`, no such step at all (an older tree:
# re-run `crew <role> init --service`); 3 the arguments of `unit`, `ended`
# or `result` refused (services.sh says why on stderr); 4 the unit is not
# installed, or not this tree's (or its user is missing): re-run `crew
# <role> init --service`; 1 any other refusal.
set -uo pipefail
PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 022

die() { echo "crew-service-root: $1" >&2; exit "${2:-1}"; }
USAGE="usage: crew-service-root.sh provision <role> <fleet> | stage <role> <fleet> <agent|credential|diagnoses.json|findings.json|planner.json> | install-unit | unit <role> host <MemoryHigh> <MemoryMax> <CPUWeight> <deadline s> [wake args…] | ended <role> | result <role>"
usage() { die "$USAGE" 2; }      # as it always was: an older tree's answer to `unit` too
badargs() { die "$USAGE" 3; }    # #1040's steps called wrong: never read as an older tree

[ "$(id -u)" -eq 0 ] || die "runs as root only (the host's root door into the box)"
SELF="$(readlink -f -- "${BASH_SOURCE[0]}")"
SHARED="$(dirname "$(dirname "$SELF")")"
# shellcheck source=shared/lib/services.sh
. "$SHARED/lib/services.sh"

UNIT_SRC="$SHARED/conf/systemd/crew-svc@.service"
UNIT_DIR=/etc/systemd/system
UNIT_DST="$UNIT_DIR/crew-svc@.service"
ENDED_DIR=/run/crew-svc

# boot_id — the box's boot, as the kernel says it.
boot_id() { tr -cd '0-9a-f-' </proc/sys/kernel/random/boot_id 2>/dev/null; }

# host_role ROLE — ROLE is one of the host's services (exit 3 when not).
host_role() { service_user "$1" host >/dev/null || exit 3; }

# put FILE TEXT — FILE holds TEXT afterwards, written whole (a temp file beside
# it, renamed over it); 0 when it changed, 1 when it already held TEXT.
put() {
  [ ! -L "$1" ] || die "$1 is a link; refusing to write through it"
  [ "$(cat "$1" 2>/dev/null)" != "$2" ] || return 1
  if ! { printf '%s\n' "$2" >"$1.new" && chown root:root "$1.new" && chmod 0644 "$1.new" && mv -f "$1.new" "$1"; }; then
    rm -f "$1.new"; die "could not write $1"
  fi
}

case "${1:-}" in
  install-unit)
    [ "$#" -eq 1 ] || usage
    [ -d /run/systemd/system ] || die "systemd does not run this box (no /run/systemd/system): a role service's runs are a systemd unit"
    { [ -f "$UNIT_SRC" ] && [ ! -L "$UNIT_SRC" ]; } || die "$UNIT_SRC is missing from the tree"
    { [ -d "$UNIT_DIR" ] && [ ! -L "$UNIT_DIR" ]; } || die "$UNIT_DIR is not a directory"
    [ ! -L "$UNIT_DST" ] || die "$UNIT_DST is a link; refusing to write through it"
    if ! cmp -s "$UNIT_SRC" "$UNIT_DST"; then
      if ! { install -m 0644 -o root -g root "$UNIT_SRC" "$UNIT_DST.new" && mv -f "$UNIT_DST.new" "$UNIT_DST"; }; then
        rm -f "$UNIT_DST.new"; die "could not write $UNIT_DST"
      fi
    fi
    systemctl daemon-reload || die "systemctl daemon-reload failed"
    echo "crew-service-root: $UNIT_DST installed" ;;
  unit)
    [ "$#" -ge 7 ] || badargs
    role="$2" fleet="$3"
    user="$(service_user "$role" "$fleet")" || exit 3
    [ "$fleet" = host ] || die "the unit runs the host's services only (crew-svc-<role>-host)" 3
    limits="$(service_unit_limits "$4" "$5" "$6" "$7")" || exit 3
    wake="$(service_unit_wake "${@:8}")" || exit 3
    { [ -f "$UNIT_DST" ] && [ ! -L "$UNIT_DST" ] && cmp -s "$UNIT_SRC" "$UNIT_DST"; } \
      || die "$UNIT_DST is not installed, or is not this tree's: crew $role init --service installs it" 4
    id -u "$user" >/dev/null 2>&1 || die "$user does not exist: crew $role init --service provisions it" 4
    d="$UNIT_DIR/crew-svc@$role.service.d"
    [ ! -L "$d" ] || die "$d is a link; refusing to write through it"
    install -d -m 0755 -o root -g root "$d" || die "could not make $d"
    changed=0
    put "$d/limits.conf" "$limits" && changed=1
    put "$d/wake.conf" "$wake" && changed=1
    # Reloaded when a drop-in changed, or when systemd says its view of the
    # unit is stale (a file changed by hand, a reload that never ran).
    if [ "$changed" -eq 0 ] && [ "$(systemctl show -p NeedDaemonReload --value "crew-svc@$role.service" 2>/dev/null)" = yes ]; then
      changed=1
    fi
    [ "$changed" -eq 0 ] || systemctl daemon-reload || die "systemctl daemon-reload failed"
    # A failed last run is reset, and its ending forgotten: what the host
    # reads next is the next run's.
    systemctl reset-failed "crew-svc@$role.service" >/dev/null 2>&1 || true
    rm -f "$ENDED_DIR/$role.ended" || die "could not clear $ENDED_DIR/$role.ended"
    echo "crew-service-root: crew-svc@$role.service ready (MemoryHigh=$4 MemoryMax=$5 CPUWeight=$6 TimeoutStartSec=$7) boot=$(boot_id)" ;;
  ended)
    # The unit's ExecStopPost=+ (root, systemd's environment): how the run
    # ended, systemd's words only, each kept to a narrow alphabet. Never
    # fails the run's stop: a failure is said in its journal.
    [ "$#" -eq 2 ] || badargs
    host_role "$2"
    w() { local v="${1:-}"; v="${v//[^A-Za-z0-9_-]/}"; printf '%s' "${v:0:64}"; }
    line="$(w "${SERVICE_RESULT:-}") $(w "${EXIT_CODE:-}") $(w "${EXIT_STATUS:-}") $(w "${INVOCATION_ID:-}")"
    if ! { install -d -m 0700 -o root -g root "$ENDED_DIR" && [ ! -L "$ENDED_DIR" ] \
           && printf '%s\n' "$line" >"$ENDED_DIR/$2.ended.new" && mv -f "$ENDED_DIR/$2.ended.new" "$ENDED_DIR/$2.ended"; }; then
      echo "crew-service-root: could not record how crew-svc@$2.service ended ($line)" >&2
    fi
    exit 0 ;;
  result)
    # The last run's ending (`ended`), or none, and the box's boot id.
    [ "$#" -eq 2 ] || badargs
    host_role "$2"
    echo "boot=$(boot_id)"
    echo "ended=$(head -1 "$ENDED_DIR/$2.ended" 2>/dev/null | tr -cd 'A-Za-z0-9_ -')" ;;
  provision)
    [ "$#" -eq 3 ] || usage
    service_provision "$2" "$3" ;;
  stage)
    [ "$#" -eq 4 ] || usage
    service_stage_file "$2" "$3" "$4" ;;
  *) usage ;;
esac
