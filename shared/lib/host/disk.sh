# shellcheck shell=bash
# shared/lib/host/disk.sh — the disk guard (#993): the storage pool the boxes
# live on must never fill.
#
# Sourced by cli/crew. Host-side only: nothing here runs inside a box, and the
# boxes are reached only through the box CLI's own doors (`box info --json`,
# `box incus <box> -- …`).
#
# WHY. A stopped box keeps its whole disk, disks only grow between resets, and
# a full btrfs pool does not fail one box: every box on the host, and the host
# itself, can go down with it. So the pool is a host finding with two marks,
# read every host pass (the operator's ruling D9):
#
#   warn      DISK_WARN_PCT, 75     snapshots beyond each member's `armed`
#                                   are pruned; the sentinel opens a warn
#   critical  DISK_CRITICAL_PCT, 90 the host pass admits nothing, no snapshot
#                                   is cut, and the sentinel opens a critical
#                                   finding, which alerts and lands in Needs you
#
# A level is cleared only DISK_HYSTERESIS_PTS (2) points under its mark, read
# against the last level the guard wrote (disk/level), so a pool at 89–90%
# does not flap. A pool that cannot be read keeps the last readable level when
# it was critical: blind is not back under.
#
# Deep-sleeping the longest-idle members at the warn mark is #993's second
# half: it builds on the drain-and-remove path that half adds.
#
# RECLAIM. A VM guest that deletes a file frees nothing on the pool until the
# guest discards those blocks, so running members are trimmed (`fstrim -av`,
# as the guest's root, through the host's box incus exec) every
# DISK_TRIM_HOURS, and before every snapshot crew cuts.
#
# VISIBILITY. disk_survey reads the pool, every box's own disk and the
# snapshots it holds, the last trim, and the GAP: pool used less what the
# instances account for. It lands in $HOST_STATE_DIR/disk/survey.json, which
# the sentinel reads (floor/disk.py) and `crew host --json` (the floor's host
# reading) carries as written (disk_survey_last); `crew disk` and `crew status`
# read it live. What the gap is made of is
# root's to itemize: shared/lib/host/pool-holders.sh, run by the operator.
#
# CREW_DISK_POOL names the pool outright (the drill's test pool, a fixture);
# otherwise the one box-profile roots its boxes on, as host_pool_bytes reads.

disk_dir() { printf '%s/disk\n' "$HOST_STATE_DIR"; }

# disk_pool_name — the pool the boxes live on.
disk_pool_name() {
  local p="${CREW_DISK_POOL:-}"
  [ -n "$p" ] || p="$(incus profile device get box-profile root pool </dev/null 2>/dev/null || true)"
  printf '%s\n' "${p:-default}"
}

# disk_amount_bytes TEXT — bytes for a figure incus prints: a bare byte count
# (--bytes), or a human one with a fraction ("483.50GiB"), which size_bytes
# does not take. Returns 1 when it does not parse.
disk_amount_bytes() {
  local v="${1// /}"
  [[ "$v" =~ ^[0-9]+$ ]] && { echo "$v"; return 0; }
  awk -v v="$v" 'BEGIN {
    if (match(v, /^[0-9]+(\.[0-9]+)?/) == 0) exit 1
    n = substr(v, 1, RLENGTH) + 0; u = substr(v, RLENGTH + 1)
    m["B"] = 1; m["kB"] = 1e3; m["KB"] = 1e3; m["MB"] = 1e6; m["GB"] = 1e9; m["TB"] = 1e12
    m["KiB"] = 1024; m["MiB"] = 1024 ^ 2; m["GiB"] = 1024 ^ 3; m["TiB"] = 1024 ^ 4
    if (!(u in m)) exit 1
    printf "%.0f\n", n * m[u]
  }'
}

# disk_pool_read — "total used pool" in bytes, or rc 1 when this account
# cannot read the pool (a restricted grant may not). --bytes first; an incus
# that predates it prints human figures, which are parsed with their fraction.
disk_pool_read() {
  local pool info total used
  pool="$(disk_pool_name)"
  info="$(incus storage info "$pool" --bytes </dev/null 2>/dev/null)" \
    || info="$(incus storage info "$pool" </dev/null 2>/dev/null)" || return 1
  total="$(awk -F': *' 'tolower($1) ~ /total space/ { print $2; exit }' <<<"$info")"
  used="$(awk -F': *' 'tolower($1) ~ /space used/ { print $2; exit }' <<<"$info")"
  total="$(disk_amount_bytes "$total" 2>/dev/null)" || return 1
  used="$(disk_amount_bytes "$used" 2>/dev/null)" || return 1
  [ "$total" -gt 0 ] || return 1
  echo "$total $used $pool"
}

# disk_marks — "warn critical" percentages, from the host policy. A warn mark
# at or past the critical one is read as the critical one: there is no warn
# band then, and the guard never acts at warn for a pool it should stop at.
disk_marks() {
  local w c
  w="$(policy_value DISK_WARN_PCT)"; c="$(policy_value DISK_CRITICAL_PCT)"
  [ "$w" -lt "$c" ] || w="$c"
  echo "$w $c"
}

DISK_HYSTERESIS_PTS=2

# disk_level_file — "level pct epoch", the last level the guard read from a
# readable pool. Written by disk_guard_pass alone.
disk_level_file() { printf '%s/level\n' "$(disk_dir)"; }
# disk_level_prev — that level, or nothing.
disk_level_prev() {
  local l
  l="$(awk 'NR == 1 { print $1; exit }' "$(disk_level_file)" 2>/dev/null || true)"
  case "$l" in ok|warn|critical) echo "$l" ;; esac
}
# disk_level_held_since — when the pool was last read, as an ISO time, for a
# level held because it cannot be read now; nothing when there is none.
disk_level_held_since() {
  local at
  at="$(awk 'NR == 1 { print $3; exit }' "$(disk_level_file)" 2>/dev/null || true)"
  [[ "${at:-}" =~ ^[0-9]+$ ]] || return 0
  date -u -d "@$at" +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || true
}
# disk_release_log — who released a held level, and when (crew disk release).
disk_release_log() { printf '%s/release.log\n' "$(disk_dir)"; }
# disk_release ACTOR — the escape hatch for a level held while the pool cannot
# be read (a pool renamed, CREW_DISK_POOL wrong, a grant changed): the
# operator says the pool is not full, the held level goes, and the release is
# logged. rc 0 and nothing changed when there is nothing held.
#
# PROOF THE TICK IS BLIND, not the caller. The operator's shell may read the
# pool differently from the service's (its own CREW_DISK_POOL, its own grant),
# so its failing to read proves nothing about the tick. Nor does an old level
# file: a tick SKIPPED for the maintenance lock (restart --all, reset --all, a
# resize) never reads the pool and looks the same. The proof is the guard's
# own record (disk_blind_file): DISK_RELEASE_BLIND_PASSES consecutive passes
# of the SERVICE's timer (CREW_TICK_SOURCE=timer, set by its unit) that could
# not read the pool, with no reading between. A `crew tick` from a shell is
# that shell's environment again, so it never counts.
DISK_RELEASE_BLIND_PASSES=2
disk_release() {
  local actor="$1" f line t _u _p since n
  f="$(disk_level_file)"
  read -r t _u _p <<<"$(disk_pool_read || true)"
  if [ -n "${t:-}" ]; then
    echo "  nothing to release: the pool $(disk_pool_name) reads now, and its level is read from it (crew disk)"
    return 0
  fi
  if [ "$(disk_level_prev)" != critical ]; then
    echo "  nothing to release: no level is held"
    return 0
  fi
  line="$(head -1 "$f" 2>/dev/null || true)"
  read -r since n <<<"$(disk_blind_read)"
  # Inverted on purpose: anything that is not a count of at least two refuses.
  if ! [ "${n:-0}" -ge "$DISK_RELEASE_BLIND_PASSES" ] 2>/dev/null; then
    echo "  REFUSED — the service tick has not itself been blind for $DISK_RELEASE_BLIND_PASSES passes in a row (${n:-0} so far): this shell cannot read the pool, but that proves nothing about the service. Nothing released — check CREW_DISK_POOL and the grant here; release after the service tick has failed to read it twice$([ "${n:-0}" != 0 ] || echo ". An older crew-tick unit never counts blind passes: run \`sudo crew service check\` (and \`sudo crew service setup\` if it drifted)")"
    return 1
  fi
  printf '%s %s by=%s held=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$(date +%s)" "$actor" "${line// /,}" \
    >>"$(disk_release_log)" || { echo "  REFUSED — the release could not be logged in $(disk_release_log); nothing released"; return 1; }
  rm -f "$f" || { echo "  FAILED — $f could not be removed"; return 1; }
  # The stored survey still says held: rewrite it, so `crew host` and the
  # floor stop showing the hold now rather than at the next pass.
  disk_survey >/dev/null 2>&1 || true
  echo "  released: the critical level held since $(date -u -d "@$(awk '{print $3}' <<<"$line")" +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || echo '?') is cleared, by $actor (logged in $(disk_release_log)); the gates pass until the pool $(disk_pool_name) can be read again"
}
# disk_released — "AT BY" of the last release, when it came after the last
# readable level (a release the pool has since overtaken says nothing).
disk_released() {
  local l at by
  l="$(tail -1 "$(disk_release_log)" 2>/dev/null || true)"
  [ -n "$l" ] || return 0
  read -r at _ by _ <<<"$l"
  [ ! -s "$(disk_level_file)" ] || return 0
  echo "$at ${by#by=}"
}

# disk_blind_file — "SINCE COUNT SOURCE": the consecutive service-timer passes
# that could not read the pool, and when the first was. Written by
# disk_guard_pass alone, on a timer pass (never a dry run, a skipped tick or a
# `crew tick` from a shell); removed by any pass that reads the pool.
disk_blind_file() { printf '%s/blind\n' "$(disk_dir)"; }
disk_blind_read() {
  local since n
  read -r since n _ <"$(disk_blind_file)" 2>/dev/null || true
  if ! [[ "${since:-}" =~ ^[0-9]{1,12}$ ]] || ! [[ "${n:-}" =~ ^[0-9]{1,9}$ ]]; then echo "0 0"; return 0; fi
  echo "$since $n"
}
disk_blind_note() { # one more blind pass
  local f since n
  f="$(disk_blind_file)"
  read -r since n <<<"$(disk_blind_read)"
  [ "$n" -gt 0 ] || since="$(date +%s)"
  mkdir -p "${f%/*}" 2>/dev/null || return 0
  { printf '%s %s timer\n' "$since" "$((n + 1))" >"$f.tmp.$$" && mv -f "$f.tmp.$$" "$f"; } 2>/dev/null \
    || rm -f "$f.tmp.$$" 2>/dev/null || true
}

disk_level_record() { # LEVEL PCT
  local f; f="$(disk_level_file)"
  mkdir -p "${f%/*}" 2>/dev/null || return 0
  { printf '%s %s %s\n' "$1" "$2" "$(date +%s)" >"$f.tmp.$$" && mv -f "$f.tmp.$$" "$f"; } 2>/dev/null \
    || rm -f "$f.tmp.$$" 2>/dev/null || true
}

# disk_level USED TOTAL [PREV] — ok | warn | critical, and the whole
# percentage. With PREV, the level the pool was last read at, a level is kept
# until the pool is DISK_HYSTERESIS_PTS under its mark.
disk_level() {
  local pct w c prev="${3:-}" h="$DISK_HYSTERESIS_PTS"
  pct=$(( $1 * 100 / $2 ))
  read -r w c <<<"$(disk_marks)"
  if [ "$pct" -ge "$c" ] || { [ "$prev" = critical ] && [ "$pct" -ge $((c - h)) ]; }; then echo "critical $pct"
  elif [ "$pct" -ge "$w" ] || { { [ "$prev" = critical ] || [ "$prev" = warn ]; } && [ "$pct" -ge $((w - h)) ]; }; then echo "warn $pct"
  else echo "ok $pct"; fi
}

# disk_level_now — "level pct" read from the pool this moment, against the
# guard's last level. A pool that cannot be read answers "critical ?" when the
# last readable level was critical — blind is not back under — and
# "unknown -" otherwise.
disk_level_now() {
  local t u _p prev
  prev="$(disk_level_prev)"
  read -r t u _p <<<"$(disk_pool_read || true)"
  if [ -z "${t:-}" ]; then
    if [ "$prev" = critical ]; then echo "critical ?"; else echo "unknown -"; fi
    return 0
  fi
  disk_level "$u" "$t" "$prev"
}

# disk_growth_gate NAME WHAT — rc 1, with the refusal printed, when the pool is
# past its critical mark (or blind after it was): WHAT ("no snapshot is cut",
# "no box is created", "it is not started") would grow the pool. An
# unreadable pool that was not critical does not refuse: the guard cannot see,
# and the per-box ceilings still stand.
disk_growth_gate() {
  local level pct c
  read -r level pct <<<"$(disk_level_now)"
  [ "$level" = critical ] || return 0
  read -r _ c <<<"$(disk_marks)"
  if [ "$pct" = "?" ]; then
    echo "  $1: REFUSED — the storage pool $(disk_pool_name) cannot be read; held at critical since $(disk_level_held_since) (its last reading, past ${c}%): $2 until it reads back under, or the operator releases it (crew disk release)"
  else
    echo "  $1: REFUSED — the storage pool $(disk_pool_name) is ${pct}% used — critical at ${c}%, cleared under $((c - DISK_HYSTERESIS_PTS))%: $2 until then (crew disk)"
  fi
  return 1
}
# disk_snapshot_gate NAME — the gate every snapshot crew cuts asks first: a
# snapshot pins blocks the pool needs back.
disk_snapshot_gate() { disk_growth_gate "$1" "no snapshot is cut"; }

# --- trim ----------------------------------------------------------------------

disk_trim_file() { printf '%s/trim/%s\n' "$(disk_dir)" "$1"; }

# disk_trim_last BOX — "epoch iso bytes rc" of BOX's last trim, or nothing.
disk_trim_last() { head -1 "$(disk_trim_file "$1")" 2>/dev/null || true; }

# disk_trim BOX — `fstrim -av` in BOX's guest, as root through the host's box
# incus exec (the tenant has no sudo). Records when, what it gave back and its
# exit status. rc is fstrim's: a guest whose filesystem refuses a discard is
# said, never retried in a loop — the next one is due a period later.
DISK_TRIM_TIMEOUT_S="${CREW_DISK_TRIM_TIMEOUT_S:-300}"
disk_trim() {
  local box="$1" out rc=0 bytes f
  out="$(timeout "$DISK_TRIM_TIMEOUT_S" box incus "$box" -- exec "{}" -- fstrim -av </dev/null 2>&1)" || rc=$?
  # "/: 12.3 GiB (13207024640 bytes) trimmed on /dev/sda2" — one per mount.
  bytes="$(grep -oE '\(([0-9]+) bytes\)' <<<"$out" | tr -dc '0-9\n' | awk '{ s += $1 } END { printf "%d", s }')"
  f="$(disk_trim_file "$box")"
  mkdir -p "${f%/*}" 2>/dev/null || true
  # Whole or not at all: a reader meeting half a record would read no trim.
  { printf '%s %s %s %s\n' "$(date +%s)" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "${bytes:-0}" "$rc" >"$f.tmp.$$" \
      && mv -f "$f.tmp.$$" "$f"; } 2>/dev/null || rm -f "$f.tmp.$$" 2>/dev/null || true
  if [ "$rc" -eq 0 ]; then
    echo "  $box: trimmed — $(size_human "${bytes:-0}") discarded to the pool"
  else
    echo "  $box: trim FAILED (rc $rc) — $(tail -1 <<<"$out")"
  fi
  return "$rc"
}

# disk_trim_owed BOX FLEET — the epoch of BOX's engine's last cleanup that
# freed space (its ~/duty/.trim-owed, "epoch bytes", as its fleet's store last
# pulled it), or nothing.
disk_trim_owed() {
  local dir="" id d v
  while IFS=$'\t' read -r id d; do [ "$id" != "$2" ] || dir="$d"; done < <(sched_fleets)
  [ -n "$dir" ] || return 0
  v="$(CONFIG_DIR="$dir" store_py state --box "$1" --name .trim-owed 2>/dev/null | head -1 | awk '{print $1}')"
  [[ "$v" =~ ^[0-9]+$ ]] && echo "$v"
  return 0
}

# disk_trim_due BOX — rc 0 when BOX's last trim is older than DISK_TRIM_HOURS
# (0 turns the schedule off), or it has none.
disk_trim_due() {
  local hours at
  hours="$(policy_value DISK_TRIM_HOURS)"
  [ "$hours" -gt 0 ] || return 1
  read -r at _ <<<"$(disk_trim_last "$1")"
  [[ "${at:-}" =~ ^[0-9]+$ ]] || return 0
  [ $(( $(date +%s) - at )) -ge $(( hours * 3600 )) ]
}

# disk_trim_before_snapshot BOX — the trim every snapshot crew cuts is owed:
# blocks the guest freed and never discarded would be pinned by the snapshot
# for as long as it lives. A failed trim is said and does not stop the cut.
disk_trim_before_snapshot() {
  disk_trim "$1" >/dev/null 2>&1 \
    || echo "  $1: NOTE — the trim before the snapshot did not complete ($(awk '{print "rc " $4}' <<<"$(disk_trim_last "$1")")); blocks the guest freed may be held by it"
  return 0
}

# --- prune ---------------------------------------------------------------------

# disk_prunable LABELS — the labels a prune removes: every one but the KEEP
# list — the reset checkpoint (`armed`, one per box: it is the newest by
# construction), box's own `bootstrapped` and `pristine` (every box has
# them; box's own rollback points), and the gold images (`gold-*`, the bake
# cache `crew new --from` clones).
disk_prune_keep() { printf '%s|bootstrapped|pristine|gold-.*\n' "${RESET_LABEL:-armed}"; }
disk_prunable() { grep -vxE -- "$(disk_prune_keep)" <<<"$1" | grep . || true; }

# disk_prune BOX DRY — delete BOX's prunable snapshots. One line per label.
disk_prune() {
  local box="$1" dry="$2" labels label n=0
  labels="$(box_snapshot_labels "$box")" || { echo "  $box: snapshots unreadable — nothing pruned"; return 0; }
  while read -r label; do
    [ -n "$label" ] || continue
    if [ "$dry" -eq 1 ]; then echo "  $box: would prune snapshot $label"; continue; fi
    if box incus "$box" -- snapshot delete "{}" "$label" </dev/null >/dev/null 2>&1; then
      echo "  $box: pruned snapshot $label"; n=$((n + 1))
    else
      echo "  $box: prune of snapshot $label FAILED"
    fi
  done <<<"$(disk_prunable "$labels")"
  DISK_PRUNED=$((DISK_PRUNED + n))
}

# --- the survey ----------------------------------------------------------------

# disk_box_json BOX — {box, state, used_bytes, cap_bytes, snapshots:[{name,
# created_at, size_bytes}]} from `box info --json` (incus list's own JSON:
# state.disk.root.usage and the snapshots' size, -1 where the driver cannot
# say). Fields that do not read are null, never zero.
disk_box_json() {
  box info "$1" --json 2>/dev/null | jq -c --arg b "$1" '
    (if type == "array" then (.[0] // {}) else . end) as $i
    | def n: if type == "number" and . >= 0 then . else null end;
    {box: $b,
     state: (($i.status // ($i.state | if type == "object" then .status else . end) // "?") | ascii_downcase),
     used_bytes: (($i.state // {}) | if type == "object" then (.disk.root.usage // null | n) else null end),
     cap: ((($i.expanded_devices // $i.devices // {}).root // {}).size // null),
     snapshots: [($i.snapshots // [])[] | {name: (.name | split("/") | last), created_at: (.created_at // null), size_bytes: (.size // null | n)}]}' 2>/dev/null \
    || jq -cn --arg b "$1" '{box: $b, state: "?", used_bytes: null, cap: null, snapshots: []}'
}

# disk_members — "box fleet role" for every member of every fleet on the host.
disk_members() {
  local id dir
  while IFS=$'\t' read -r id dir; do
    [ -n "$dir" ] || continue
    awk -v f="$id" '!/^[[:space:]]*(#|$)/ && NF >= 3 { print $1, f, $3 }' "$dir/fleet.roster" 2>/dev/null
  done < <(sched_fleets)
}

# disk_survey — the whole reading as one JSON document, written to
# $HOST_STATE_DIR/disk/survey.json (what the sentinel reads) and printed.
# disk_survey_last — the survey the last host pass (or `crew disk`) wrote, or
# nothing. What `crew host` carries: the host reading is the floor's, polled
# often, and a live survey asks incus and every box again on each poll (a
# `box info` per box) — the floor's member page waited on it. The level the
# gates act on is always read live; this is the picture, at most a pass old,
# with its own `at`. `crew disk` is the live reading.
disk_survey_last() {
  local f; f="$(disk_dir)/survey.json"
  [ -s "$f" ] && jq -e 'type == "object"' "$f" >/dev/null 2>&1 || return 0
  cat "$f"
}

disk_survey() {
  local f s
  f="$(disk_dir)/survey.json"
  s="$(disk_survey_json)" || return 1
  mkdir -p "$(disk_dir)" 2>/dev/null || true
  { printf '%s\n' "$s" >"$f.tmp.$$" && mv -f "$f.tmp.$$" "$f"; } 2>/dev/null || rm -f "$f.tmp.$$" 2>/dev/null
  printf '%s\n' "$s"
}

# disk_survey_json — the reading, printed and written nowhere: what the live
# read verbs (`crew status`, `crew disk`) show; `crew host` carries the copy
# disk_survey last wrote. The holders the operator's
# root itemizer last recorded (disk/holders.json) ride along, with their age,
# and fill a snapshot's size where incus could not give one.
disk_survey_json() {
  local t="" u="" p level="unknown" pct="" w c b rows="" members trims="" line holders last held=false released=""
  last="$(head -1 "$(disk_level_file)" 2>/dev/null || true)"
  # The level the gates act on, read the way they read it (disk_level_now):
  # this reading never tells a level the gates do not hold. The host reading
  # (`crew host`, the floor) is the stored copy, and may lag the gates by up
  # to one pass.
  read -r level pct <<<"$(disk_level_now)"
  if [ "$pct" = "?" ]; then held=true; pct=""; fi   # held: no figure, the last reading is in last_readable
  if [ "$pct" = "-" ]; then pct=""; fi              # unreadable and not held: no figure
  read -r t u p <<<"$(disk_pool_read || true)"
  [ -n "$t" ] || released="$(disk_released)"
  [ -n "$p" ] || p="$(disk_pool_name)"
  read -r w c <<<"$(disk_marks)"
  members="$(disk_members)"
  while read -r b; do
    [ -n "$b" ] || continue
    rows="$rows$(disk_box_json "$b")"$'\n'
    line="$(disk_trim_last "$b")"
    [ -z "$line" ] || trims="$trims$b $line"$'\n'
  done < <(box_names)
  holders="$(disk_dir)/holders.json"
  [ -f "$holders" ] && jq -e . "$holders" >/dev/null 2>&1 || holders=/dev/null
  jq -n --arg rows "$rows" --arg members "$members" --arg trims "$trims" \
    --arg t "$t" --arg u "$u" --arg p "$p" --arg level "$level" --arg pct "$pct" --arg last "$last" \
    --argjson heldlvl "$held" --arg released "$released" \
    --argjson w "$w" --argjson c "$c" --argjson hyst "$DISK_HYSTERESIS_PTS" --argjson now "$(date +%s)" \
    --slurpfile h "$holders" '
    def num: if . == "" then null else (tonumber? // null) end;
    def bytes: if . == null then null else
      (capture("^(?<n>[0-9]+)(?<u>[A-Za-z]*)$") // null) as $m
      | if $m == null then null else ($m.n | tonumber) * ({"":1,"B":1,"KiB":1024,"MiB":1048576,"GiB":1073741824,"TiB":1099511627776,"kB":1000,"KB":1000,"MB":1000000,"GB":1000000000,"TB":1000000000000}[$m.u] // 0) end end;
    ($h[0] // null) as $held
    | ($members | split("\n") | map(select(length > 0) | split(" ") | {key: .[0], value: {fleet: .[1], role: .[2]}}) | from_entries) as $m
    | ($trims | split("\n") | map(select(length > 0) | split(" ") | {key: .[0], value: {at: (.[2] // null), bytes: (.[3] // "" | tonumber? // null), rc: (.[4] // "" | tonumber? // null)}}) | from_entries) as $tr
    | [$rows | split("\n")[] | select(length > 0) | fromjson
       | . as $r
       | .snapshots |= map(. as $s | .size_bytes = ($s.size_bytes // ((($held // {}).snapshots // {})[$r.box + "/" + $s.name] // null)))
       | .snapshot_bytes = (if (.snapshots | length) == 0 then 0
                            elif all(.snapshots[]; .size_bytes != null) then ([.snapshots[].size_bytes] | add)
                            else null end)
       | .cap_bytes = (.cap | bytes)
       | .member = ($m[.box] != null) | .fleet = ($m[.box].fleet // null) | .role = ($m[.box].role // null)
       | .last_trim = ($tr[.box] // null)] as $boxes
    | ([$boxes[].used_bytes // 0] | add // 0) as $inst
    | ([$boxes[].snapshot_bytes // 0] | add // 0) as $snaps
    | {at: $now, pool: (if $t == "" then {name: $p, readable: false} else
         {name: $p, readable: true, total_bytes: ($t | num), used_bytes: ($u | num), pct: ($pct | num)} end),
       level: $level, marks: {warn_pct: $w, critical_pct: $c, hysteresis_pts: $hyst},
       blind: ($t == ""), held: $heldlvl,
       held_since: (if $heldlvl then ($last | split(" ") | .[2] | tonumber? // null | if . == null then null else todate end) else null end),
       released: (if $released == "" then null else ($released | split(" ") | {at: .[0], by: .[1]}) end),
       last_readable: ($last | split(" ") | if length >= 3 and (.[0] | test("^(ok|warn|critical)$")) then {level: .[0], pct: (.[1] | tonumber? // null), at: (.[2] | tonumber? // null)} else null end),
       instances_bytes: $inst, snapshots_bytes: $snaps,
       gap_bytes: (if $t == "" then null else (($u | num) - $inst - $snaps) end),
       unknown_snapshot_sizes: ([$boxes[] | select(.snapshot_bytes == null) | .box]),
       holders: (if $held == null then null else {at: $held.at, total_held_bytes: $held.total_held_bytes} end),
       boxes: $boxes}'
}

# disk_status_box BOX — the one line `crew status <box>` gives the disk.
disk_status_box() {
  local j line
  j="$(disk_box_json "$1")"
  line="$(disk_trim_last "$1")"
  jq -r --arg trim "$line" '
    def h: if . == null then "?" elif . >= 1073741824 then "\((. / 1073741824 * 10 | floor) / 10)GiB"
      elif . >= 1048576 then "\(. / 1048576 | floor)MiB" else "\(.)B" end;
    ($trim | split(" ")) as $t
    | "disk: \(.used_bytes | h) used of a \(.cap // "?") cap · snapshots: \(if (.snapshots | length) == 0 then "none" else (.snapshots | map(.name + " " + (.size_bytes | h)) | join(", ")) end) · last trim: \(if $trim == "" then "never" elif ($t | length) < 4 or (($t[3] // "") | test("^[0-9]+$") | not) then "unreadable (\($trim))" elif $t[3] != "0" then "\($t[1]) FAILED (rc \($t[3]))" else "\($t[1]), \($t[2] | tonumber? // null | h) discarded" end)"' <<<"$j"
}

# disk_human BYTES|null — a human figure with at most one decimal (cut, not
# rounded: the jq reports print the same figure), "?" for null.
disk_human() {
  [[ "${1:-}" =~ ^-?[0-9]+$ ]] || { echo "?"; return 0; }
  awk -v b="$1" 'BEGIN { s = b < 0 ? "-" : ""; b = b < 0 ? -b : b
    split("B KiB MiB GiB TiB", u, " "); i = 1
    while (b >= 1024 && i < 5) { b /= 1024; i++ }
    if (i == 1) { printf "%s%d%s\n", s, b, u[i]; exit }
    v = sprintf("%.1f", int(b * 10) / 10); sub(/\.0$/, "", v)
    printf "%s%s%s\n", s, v, u[i] }'
}

# disk_report SURVEY [MEMBERS_ONLY] — the survey as the operator reads it: the
# pool and its gap, then one row per box (or per member).
disk_report() {
  local s="$1" only="${2:-0}"
  jq -r --argjson only "$only" '
    def h: if . == null then "?" else
      (if . < 0 then "-" else "" end) as $s | (if . < 0 then -. else . end) as $b
      | if $b >= 1099511627776 then "\($s)\(($b / 1099511627776 * 10 | floor) / 10)TiB"
        elif $b >= 1073741824 then "\($s)\(($b / 1073741824 * 10 | floor) / 10)GiB"
        elif $b >= 1048576 then "\($s)\(($b / 1048576 | floor))MiB" else "\($s)\($b)B" end end;
    (if .pool.readable then
      "disk — pool \(.pool.name): \(.pool.used_bytes | h) of \(.pool.total_bytes | h) (\(.pool.pct)%) · \(.level | ascii_upcase) (warn \(.marks.warn_pct)% · critical \(.marks.critical_pct)%)",
      "  instances \(.instances_bytes | h) · snapshots \(.snapshots_bytes | h)\(if (.unknown_snapshot_sizes | length) > 0 then " (+ unsized on \(.unknown_snapshot_sizes | join(", ")))" else "" end) · GAP \(.gap_bytes | h) held by nothing an instance accounts for"
     elif .held then "disk — pool \(.pool.name): HELD at critical since \(.held_since // "?"): pool unreadable (last read \(.last_readable.pct // "?")%); nothing that grows disk is admitted until it reads back under, or: crew disk release"
     else "disk — pool \(.pool.name): not readable from this account; the guard is blind (incus storage info)\(if .released != null then " · a held critical level was released by \(.released.by) at \(.released.at)" else "" end)" end),
    (if .holders != null then "  the gap itemized by root at \(.holders.at) (pool-holders.sh --record)" else empty end),
    "",
    "  \("BOX" | .[0:26] + (" " * (26 - length))) \("STATE" + " " * 4) \("DISK" + " " * 5) \("CAP" + " " * 4) \("SNAPSHOTS" + " " * 21) LAST TRIM",
    (.boxes[] | select($only == 0 or .member)
      | (.snapshots | map(.name + "=" + (.size_bytes | h)) | join(",")) as $sn
      | "  \(.box | .[0:26] + (" " * ([26 - length, 0] | max))) \(.state | .[0:8] + (" " * ([8 - length, 0] | max))) \((.used_bytes | h) + (" " * ([8 - ((.used_bytes | h) | length), 0] | max))) \(((.cap // "?")) + (" " * ([7 - ((.cap // "?") | length), 0] | max))) \((if $sn == "" then "-" else $sn end) + (" " * ([30 - (if $sn == "" then 1 else ($sn | length) end), 0] | max))) \(if .last_trim == null then "never" elif .last_trim.rc == null then "unreadable record" elif .last_trim.rc != 0 then "\(.last_trim.at) FAILED rc \(.last_trim.rc)" else "\(.last_trim.at) (\(.last_trim.bytes | h))" end)")' <<<"$s"
}

# --- the guard -----------------------------------------------------------------

# disk_guard_pass DRY — run at the top of every host pass. Reads the pool
# against the last level it read (hysteresis); trims at most
# DISK_TRIMS_PER_PASS running members that are due, the longest untrimmed
# first, so the pass is never held for a whole fleet's trims at once and the
# trims spread across passes; past
# the warn mark prunes; past the critical mark says the host stops growing. A
# pool that cannot be read keeps a critical level it last read. Leaves
# DISK_LEVEL and DISK_PCT ("?" when blind) for the host pass's admission.
# Quiet on an ok pool: a trim is the only line.
DISK_LEVEL=unknown
DISK_PCT=""
DISK_PRUNED=0
DISK_TRIMS_PER_PASS="${CREW_DISK_TRIMS_PER_PASS:-2}"
disk_guard_pass() {
  local dry="${1:-0}" t u p w c b _f _r prev trims=0 due=0
  DISK_LEVEL=unknown; DISK_PCT=""; DISK_PRUNED=0
  prev="$(disk_level_prev)"
  read -r t u p <<<"$(disk_pool_read || true)"
  read -r w c <<<"$(disk_marks)"
  # A blind pass counts only from the service's own timer (see disk_release).
  if [ -z "${t:-}" ] && [ "$dry" -eq 0 ] && [ "${CREW_TICK_SOURCE:-}" = timer ]; then disk_blind_note; fi
  if [ -n "${t:-}" ]; then
    read -r DISK_LEVEL DISK_PCT <<<"$(disk_level "$u" "$t" "$prev")"
    [ "$dry" -eq 1 ] || { disk_level_record "$DISK_LEVEL" "$DISK_PCT"; rm -f "$(disk_blind_file)" 2>/dev/null || true; }
    if [ "$DISK_LEVEL" = warn ] || [ "$DISK_LEVEL" = critical ]; then
      echo "disk: pool $p is ${DISK_PCT}% used ($(disk_human "$u") of $(disk_human "$t")) — ${DISK_LEVEL^^} (warn ${w}% · critical ${c}%)"
    fi
  elif [ "$prev" = critical ]; then
    DISK_LEVEL=critical; DISK_PCT="?"
    echo "disk: pool $(disk_pool_name) cannot be read — HELD at critical since $(disk_level_held_since), its last reading, until it reads back under or the operator releases it (crew disk release)"
  fi
  # The due members, the longest untrimmed first (never trimmed: 0). A box
  # whose engine cleaned up since its last trim (its `.trim-owed`, #993 A)
  # goes first, due or not: what it freed reaches the pool only by a trim.
  local at queue="" owed fl
  while read -r b fl _r; do
    [ -n "$b" ] || continue
    [ "$(box_state "$b" </dev/null)" = running ] || continue
    read -r at _ <<<"$(disk_trim_last "$b")"
    [[ "${at:-}" =~ ^[0-9]+$ ]] || at=0
    owed="$(disk_trim_owed "$b" "$fl" </dev/null)"
    if [ -n "$owed" ] && [ "$owed" -gt "$at" ]; then
      queue="${queue}0 $b"$'\n'
      continue
    fi
    disk_trim_due "$b" || continue
    queue="$queue$at $b"$'\n'
  done <<<"$(disk_members)"
  while read -r at b; do
    [ -n "${b:-}" ] || continue
    due=$((due + 1))
    [ "$trims" -lt "$DISK_TRIMS_PER_PASS" ] || continue
    trims=$((trims + 1))
    if [ "$dry" -eq 1 ]; then echo "  $b: trim due"; continue; fi
    disk_trim "$b" || true
  done <<<"$(sort -n -k1,1 <<<"$queue")"
  [ "$due" -le "$trims" ] || echo "  $((due - trims)) more trim(s) due — taken in the next passes, $DISK_TRIMS_PER_PASS at a time"
  # Deep sleep (#993 B2), every pass and at every level, a blind one too: a
  # member idle past its threshold, and past the warn mark the longest idle
  # first. Ahead of the prune: a sleep loses nothing, a prune a rollback point.
  sleep_pass "$dry" "$DISK_LEVEL"
  if [ "$SLEEP_SLEPT" -gt 0 ] && [ -n "${t:-}" ]; then
    read -r t u p <<<"$(disk_pool_read || true)"
    if [ -n "${t:-}" ]; then
      read -r DISK_LEVEL DISK_PCT <<<"$(disk_level "$u" "$t" "$DISK_LEVEL")"
      [ "$dry" -eq 1 ] || disk_level_record "$DISK_LEVEL" "$DISK_PCT"
      echo "  $SLEEP_SLEPT member(s) deep-slept: the pool reads ${DISK_PCT}% now — ${DISK_LEVEL^^}"
    fi
  fi
  if [ -n "${t:-}" ] && { [ "$DISK_LEVEL" = warn ] || [ "$DISK_LEVEL" = critical ]; }; then
    while read -r b _f _r; do
      [ -n "$b" ] || continue
      box_exists "$b" || continue
      disk_prune "$b" "$dry"
    done <<<"$(disk_members)"
  fi
  if [ "$DISK_LEVEL" = critical ]; then
    echo "  the pool is past its critical mark: nothing is admitted and no snapshot is cut until it is back under $((c - DISK_HYSTERESIS_PTS))%; the sentinel tells the operator"
  fi
  [ "$dry" -eq 1 ] || disk_survey >/dev/null 2>&1 || true
}

# disk_admission_hold — the reason the host pass holds a candidate for the
# disk, or nothing. Every candidate: a box that wakes writes to its disk.
disk_admission_hold() {
  [ "$DISK_LEVEL" = critical ] || return 0
  local c; read -r _ c <<<"$(disk_marks)"
  if [ "$DISK_PCT" = "?" ]; then
    echo "disk: the storage pool cannot be read; held at critical since $(disk_level_held_since) (past ${c}%) — nothing that grows disk is admitted (crew disk release)"
  else
    echo "disk: the storage pool is ${DISK_PCT}% used — critical at ${c}%, cleared under $((c - DISK_HYSTERESIS_PTS))% — nothing that grows disk is admitted"
  fi
}
