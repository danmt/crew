#!/bin/bash -p
# crew-service-root.sh — what the host does AS ROOT in a role service's box
# (#994 part 2, PR B): provision the role's user and folder, stage a file
# into that folder, and install and ready the unit its runs are (#1040).
# Nothing else.
#
#   crew-service-root.sh provision <role> <fleet>
#   crew-service-root.sh stage <role> <fleet> <agent|credential|diagnoses.json|findings.json>   (the file on stdin;
#                                                 the input only the role's own: services.sh service_input)
#   crew-service-root.sh install-unit
#   crew-service-root.sh unit <role> host <MemoryHigh> <MemoryMax> <CPUWeight> <deadline s> [wake args…]
#
# THE UNIT (#1040). install-unit puts this tree's template,
# shared/conf/systemd/crew-svc@.service, at /etc/systemd/system (root's, 0644)
# and reloads systemd. `unit` readies one role's run, before every run: the
# template must be the one this tree holds (else exit 4: `crew <role> init
# --service` installs it), the instance's drop-ins are written from the
# arguments — limits.conf (the limits and TimeoutStartSec=, the deadline) and
# wake.conf (CREW_SVC_WAKE_ARGS, the wake's own arguments), rendered and
# checked by services.sh (service_unit_limits, service_unit_wake) — only when
# they change, systemd reloaded only then, and a failed last run reset, so
# what `systemctl show` says next is the next run's.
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
# Exit: 0 done; 2 usage; 4 the unit is not installed, or not this tree's (or
# its user is missing): re-run `crew <role> init --service`; 1 any other
# refusal (services.sh says why on stderr).
set -uo pipefail
PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 022

die() { echo "crew-service-root: $1" >&2; exit "${2:-1}"; }
usage() { die "usage: crew-service-root.sh provision <role> <fleet> | stage <role> <fleet> <agent|credential|diagnoses.json|findings.json> | install-unit | unit <role> host <MemoryHigh> <MemoryMax> <CPUWeight> <deadline s> [wake args…]" 2; }

[ "$(id -u)" -eq 0 ] || die "runs as root only (the host's root door into the box)"
SELF="$(readlink -f -- "${BASH_SOURCE[0]}")"
SHARED="$(dirname "$(dirname "$SELF")")"
# shellcheck source=shared/lib/services.sh
. "$SHARED/lib/services.sh"

UNIT_SRC="$SHARED/conf/systemd/crew-svc@.service"
UNIT_DIR=/etc/systemd/system
UNIT_DST="$UNIT_DIR/crew-svc@.service"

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
    [ "$#" -ge 7 ] || usage
    role="$2" fleet="$3"
    user="$(service_user "$role" "$fleet")" || exit 2
    [ "$fleet" = host ] || die "the unit runs the host's services only (crew-svc-<role>-host)" 2
    limits="$(service_unit_limits "$4" "$5" "$6" "$7")" || exit 2
    wake="$(service_unit_wake "${@:8}")" || exit 2
    { [ -f "$UNIT_DST" ] && [ ! -L "$UNIT_DST" ] && cmp -s "$UNIT_SRC" "$UNIT_DST"; } \
      || die "$UNIT_DST is not installed, or is not this tree's: crew $role init --service installs it" 4
    id -u "$user" >/dev/null 2>&1 || die "$user does not exist: crew $role init --service provisions it" 4
    d="$UNIT_DIR/crew-svc@$role.service.d"
    [ ! -L "$d" ] || die "$d is a link; refusing to write through it"
    install -d -m 0755 -o root -g root "$d" || die "could not make $d"
    changed=0
    put "$d/limits.conf" "$limits" && changed=1
    put "$d/wake.conf" "$wake" && changed=1
    [ "$changed" -eq 0 ] || systemctl daemon-reload || die "systemctl daemon-reload failed"
    # A failed last run is reset: Result= and ExecMainStatus= are the next run's.
    systemctl reset-failed "crew-svc@$role.service" >/dev/null 2>&1 || true
    echo "crew-service-root: crew-svc@$role.service ready (MemoryHigh=$4 MemoryMax=$5 CPUWeight=$6 TimeoutStartSec=$7)" ;;
  provision)
    [ "$#" -eq 3 ] || usage
    service_provision "$2" "$3" ;;
  stage)
    [ "$#" -eq 4 ] || usage
    service_stage_file "$2" "$3" "$4" ;;
  *) usage ;;
esac
