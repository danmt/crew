# shellcheck shell=bash
# services.sh — a judgment role as a service: its unix user and its state
# folder (#994, ruling D2).
#
# A role that only judges runs as a process in a box it shares (the host box
# for planner, sentinel and mechanic; one fleet box per fleet for the rest —
# the 2026-12-09 amendment), with no shell and only its own MCP server. What
# keeps one role from reading another's state is the unix boundary set up
# here: one user per role and fleet, owning one 0700 folder, and nothing else.
#
#   service_user ROLE FLEET      crew-svc-<role>-<fleet>, or refused
#   service_dir  ROLE FLEET      $CREW_SERVICES_DIR/<fleet>/<role>
#   service_provision ROLE FLEET as root: the user and its folder, idempotent
#
# THE USER IS A SYSTEM USER (uid below 1000), with no login shell and no
# password. That is load-bearing, not tidiness: box_in (shared/lib/box-entry.sh)
# enters a box as its ONE regular user (uid 1000-59999), and a second regular
# user would make every box door refuse "cannot tell which is the agent".
#
# THE FOLDER, owned by the user, mode 0700:
#   home/       the CLI's HOME (its own config, sessions); never a credential
#               but the agent's own login
#   work/       the CLI's working directory: empty — a service reads no code
#   tmp/        its TMPDIR
#   outbox/     tmp/ new/ cur/ — the bus maildir its MCP server writes (#984)
#   agent       the agent profile it runs on (claude, …), written by the engine
#   credential  0600: the agent's own login token, written by the engine
#   diagnoses.json (the mechanic) — what the engine staged for this wake
#
# Root (the engine, through the box's root door) writes the staged files and
# reads the outbox; the role's user reads and writes only its own folder.

CREW_SERVICES_DIR="${CREW_SERVICES_DIR:-/var/lib/crew-services}"
# The roles that run as services, and the server each is given (D1). A role
# not listed here has no MCP server yet and cannot be woken as a service.
SERVICE_ROLES="mechanic"

service_server() { # ROLE — the MCP server's name and script, or refused
  case "$1" in
    mechanic) printf '%s\n' "crew-mechanic crew-mcp-mechanic.py" ;;
    *) return 1 ;;
  esac
}

service_name_ok() { [[ "$1" =~ ^[a-z][a-z0-9-]{0,31}$ ]]; }

service_user() { # ROLE FLEET
  local role="$1" fleet="$2" user
  service_name_ok "$role" || { echo "services: '$role' is not a role name" >&2; return 2; }
  service_name_ok "$fleet" || { echo "services: '$fleet' is not a fleet id" >&2; return 2; }
  case " $SERVICE_ROLES " in *" $role "*) ;; *) echo "services: $role does not run as a service yet" >&2; return 2 ;; esac
  user="crew-svc-$role-$fleet"
  # useradd's own limit: 32 characters.
  [ "${#user}" -le 32 ] || { echo "services: $user is past the 32 characters a unix user may have — shorten the fleet id" >&2; return 2; }
  printf '%s\n' "$user"
}

service_dir() { # ROLE FLEET
  service_user "$1" "$2" >/dev/null || return 2
  printf '%s\n' "$CREW_SERVICES_DIR/$2/$1"
}

service_provision() { # ROLE FLEET — as root; prints what it made
  local user dir d
  user="$(service_user "$1" "$2")" || return 2
  dir="$(service_dir "$1" "$2")" || return 2
  [ "$(id -u)" -eq 0 ] || { echo "services: provisioning $user needs root" >&2; return 1; }
  if ! id -u "$user" >/dev/null 2>&1; then
    useradd --system --user-group --no-create-home --home-dir "$dir/home" \
      --shell /usr/sbin/nologin --comment "crew $1 service ($2)" "$user" \
      || { echo "services: useradd $user failed" >&2; return 1; }
    echo "services: made the user $user"
  fi
  # The parent is root's and searchable, never listable by a role: one role
  # cannot even see which others exist on this box.
  install -d -m 0711 -o root -g root "$CREW_SERVICES_DIR" "$CREW_SERVICES_DIR/$2" || return 1
  install -d -m 0700 -o "$user" -g "$user" "$dir" || return 1
  for d in home work tmp outbox outbox/tmp outbox/new outbox/cur; do
    install -d -m 0700 -o "$user" -g "$user" "$dir/$d" || return 1
  done
  echo "services: $dir is $user's, 0700"
}

# service_stage_file ROLE FLEET NAME — as root: stdin becomes <dir>/NAME,
# owned by the role's user, 0600, written whole (tmp + rename).
service_stage_file() {
  local user dir tmp
  user="$(service_user "$1" "$2")" || return 2
  dir="$(service_dir "$1" "$2")" || return 2
  case "$3" in agent|credential|diagnoses.json) ;; *) echo "services: '$3' is not a file the engine stages" >&2; return 2 ;; esac
  tmp="$(mktemp "$dir/.stage.XXXXXX")" || return 1
  if ! { cat >"$tmp" && chmod 0600 "$tmp" && chown "$user:$user" "$tmp" && mv -f "$tmp" "$dir/$3"; }; then
    rm -f "$tmp"; return 1
  fi
}
