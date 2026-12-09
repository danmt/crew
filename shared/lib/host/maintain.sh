# shared/lib/host/maintain.sh — the engine runs each driver=crew repository's
# pinned ceremony on the host tick (#985).
#
# A repository whose .github/labels.conf says driver=crew hands its labels,
# reruns, merges and release guard to crew's engine: every tick runs its
# pinned ceremony's `ceremony-maintain --repo`, from the cursor the last pass
# printed. fleet-floor/server/floor/maintain.py is the runner (the floor runs
# the same module for an outbox ask); this is the tick's door to it. The
# tick's job log carries one line per repository: the pass, its exit, and the
# API it cost.
#
# shellcheck shell=bash

maintain_py() {
  CREW_HOST_STATE_DIR="$HOST_STATE_DIR" python3 "$CREW_ROOT/fleet-floor/server/floor/maintain.py" "$@"
}

# tick_maintain DRY_RUN — a ceremony-maintain pass for each driver=crew
# repository this fleet works. Its failures are said and never fail the tick:
# the tick's own work (waking, stopping) does not wait on a board's
# bookkeeping. A host with no App says so once, and runs nothing.
tick_maintain() {
  local dry="$1" repos
  mapfile -t repos < <(production_registry)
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
