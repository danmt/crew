# shared/lib/host/maintain.sh — the engine runs each driver=crew repository's
# pinned ceremony after the host tick (#985).
#
# A repository whose .github/labels.conf says driver=crew hands its labels,
# reruns, merges and release guard to crew's engine: every tick runs its
# pinned ceremony's `ceremony-maintain --repo`, from the cursor the last pass
# printed. fleet-floor/server/floor/maintain.py is the runner (the floor runs
# the same module for an outbox ask); this is the tick's door to it.
#
# THE HOST LOCK IS NEVER HELD HERE. cmd_tick runs this after host_job has
# released the host maintenance lock (a walk over every fleet runs it once,
# after the host pass): a pass can take minutes, and nothing long-running may
# hold up waking, stopping, the daily restart or the weekly reset. The runner
# keeps its own budget under the five-minute timer, takes only the
# per-repository locks, and skips a step while the last tick's still runs.
#
# shellcheck shell=bash

maintain_py() {
  CREW_HOST_STATE_DIR="$HOST_STATE_DIR" python3 "${CREW_MAINTAIN_PY:-$CREW_ROOT/fleet-floor/server/floor/maintain.py}" "$@"
}

# tick_maintain DRY_RUN — repositories on stdin, one per line: a
# ceremony-maintain pass for each that is driver=crew. Its failures are said
# and never fail the tick. A host with no App says so once, and runs nothing.
tick_maintain() {
  local dry="$1" repos
  mapfile -t repos < <(awk 'NF && $1 !~ /^#/ { print $1 }' | awk '!seen[$0]++')
  [ "${#repos[@]}" -gt 0 ] || return 0
  if ! engine_configured; then
    echo "  maintain: the engine has no GitHub App — no driver=crew repository is maintained (crew engine set)"
    return 0
  fi
  if [ "$dry" -eq 1 ]; then
    maintain_py tick --dry-run "${repos[@]}" || true
  else
    maintain_py tick "${repos[@]}" || true
  fi
}

# tick_maintain_logged DRY_RUN — tick_maintain, its lines also appended to the
# host job log (outside the lock: appends, never a rotation).
tick_maintain_logged() {
  local dry="$1"
  { echo "$(date -u '+%Y-%m-%dT%H:%M:%SZ') maintain run start"
    tick_maintain "$dry"
    echo "$(date -u '+%Y-%m-%dT%H:%M:%SZ') maintain run end"
  } 2>&1 | tee -a "$HOST_JOB_LOG"
  return 0
}

# fleet_walk_registries — every walked fleet's work registry (a fleet off the
# host schedule is not walked, so not maintained by the tick).
fleet_walk_registries() {
  local id dir
  while IFS=$'\t' read -r id dir; do
    [ -n "$id" ] || continue
    ! grep -qE '^[[:space:]]*HOST_SCHEDULE=["'"'"']?off' "$dir/fleet.conf" 2>/dev/null || continue
    registry_entries "$dir/repos.txt"
  done < <(fleet_dirs)
}

# maintain_yq_ok [PATH] — 0 when PATH's yq is mikefarah's v4, which ceremony's
# labels-scope needs on the engine host. Prints what it found otherwise.
maintain_yq_ok() {
  local said
  said="$(PATH="${1:-$PATH}" yq --version 2>&1)" || { echo "no yq on the PATH"; return 1; }
  if grep -q mikefarah <<<"$said" && grep -qE '\bversion v?4\.[0-9]+' <<<"$said"; then return 0; fi
  echo "found '$(head -n1 <<<"$said" | cut -c1-80)'"
  return 1
}
