# shellcheck shell=bash
# shared/lib/host/sentsvc.sh — the sentinel as a service, from the host
# (#994): its descriptor and hooks on the role-agnostic layer
# (shared/lib/host/rolesvc.sh). Sourced by cli/crew after it.
#
# THE SWITCH: SENTINEL_SERVICE_BOX=<box> in the sentinel chair fleet's
# fleet.conf, unset by default (the default flips only after the drill's
# numbers, as the mechanic's). Unset, nothing here runs and the sentinel box
# diagnoses findings as it always has.
#
# WHAT IT ANSWERS: the instruments' open findings (sentinel_pass, run just
# before in the same host section) that no wake of the service has been
# handed yet — the same rule as the box's .seen-sentinel ledger: a finding is
# handed once per opening (`<id> <since>`), and only a wake that ends 0 marks
# it (service/handed, by the watcher). At most SENTSVC_MAX findings a wake;
# the rest wait for the next. Each is staged with its evidence, bounded, as
# findings.json ({home, boxes, findings: [evidence…]}); the host's own copy
# beside it (sentinel-staged.json) is what floor/diagnosis.py checks every
# diagnosis against. The floor of the sentinel fleet collects its outbox and
# the engine opens or updates each diagnosis as its App.
#
# THE WAKE, as rolesvc.sh runs it (no args of its own: the sentinel has no
# autonomy, it never acts):
#
#     box exec BOX -- /usr/bin/env -i PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 \
#       /usr/sbin/runuser -u crew-svc-sentinel-host -- \
#       /opt/crew/shared/bin/crew-service-wake.sh sentinel host

SENTSVC_MAX=8

# shellcheck disable=SC2034  # the descriptor, read by rolesvc.sh
svc_role_sentinel() {
  SVC_IN=findings; SVC_ONE=finding; SVC_OUT=diagnoses; SVC_STAGE=findings.json
  SVC_LIST_JQ='[.findings[].id] | join(" ")'
}

sentinelsvc_unreadable() { echo "the instruments' open findings could not be read"; }
sentinelsvc_none() { echo "no finding waits for a diagnosis"; }

# sentinelsvc_items HOME SD — the open findings no wake has been handed (by
# their opening, `<id> <since>`), at most SENTSVC_MAX, each with its
# evidence bounded; 1 when the evidence cannot be read. The handed ledger
# keeps only the openings still open.
sentinelsvc_items() {
  local sd="$2" ev handed
  local -a args
  mapfile -t args < <(sentinel_args)
  ev="$(sentinel_py evidence "${args[@]}" 2>/dev/null)" || return 1
  jq -e '.findings | type == "array"' >/dev/null 2>&1 <<<"$ev" || return 1
  # jq prints [] for a missing file before it fails: read only one that is there.
  handed='[]'
  if [ -f "$sd/handed" ]; then
    handed="$(jq -cR -s 'split("\n") | map(select(length > 0))' "$sd/handed")" || return 1
  fi
  # Forget the openings that are closed: the ledger never grows past what is open.
  if [ -f "$sd/handed" ]; then
    jq -r --argjson h "$handed" '[.findings[] | "\(.id) \(.since)"] as $open | $h[] | select(. as $k | $open | index($k))' \
      <<<"$ev" >"$sd/handed.tmp" 2>/dev/null && mv -f "$sd/handed.tmp" "$sd/handed"
  fi
  jq -c --argjson h "$handed" --argjson max "$SENTSVC_MAX" '
    def cut(n): if type == "string" then .[0:n] else . end;
    [.findings[] | select(("\(.id) \(.since)") as $k | $h | index($k) | not)] | .[:$max]
    | map({key: "\(.id) \(.since)", label: .id,
           evidence: {id, kind, subject, fleet, severity, what, since, last, needs_human,
                      evidence: ((.evidence // {}) | tojson | .[0:2000]),
                      duty_log: ((.duty_log // [])[-40:] | map(cut(300))),
                      sessions: ((.sessions // [])[:8]),
                      queue: ((.queue // [])[:5]),
                      spend: {member: ((.spend.member // [])[:5]), accounts: ((.spend.accounts // [])[:10])}}})' \
    <<<"$ev"
}

# sentinelsvc_staged HOME BOXES — what the wake reads (stdin: the items).
sentinelsvc_staged() {
  jq -c --arg home "$1" --argjson boxes "$2" '{home: $home, boxes: $boxes, findings: [.[].evidence]}'
}

# The openings this wake is handed (the watcher moves them into `handed`
# once it ends 0).
sentinelsvc_handing() { jq -r '.[].key'; }

# shellcheck disable=SC2034  # read by svc_pass
sentinelsvc_wake_extra() { SVC_WAKE_EXTRA=(); SVC_WAKE_NOTE=""; }
