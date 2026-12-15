# cli/lib/status.sh — what a box reports: the engine and vitals rows,
# convergence, crew status and crew host.
# Sourced by cli/crew; no module runs on its own (#1058).
# shellcheck shell=bash


# engine_report NAME [--paths] — ONE exec: which engine this box carries, and
# whether its files are still that engine (#159).
#
# Both facts on the same round trip because `crew status` needs both on every
# row and the budget was explicit: no additional round trip per box. This
# replaces the bare `head -1 ~/duty/VERSION` that hired_at used to make, so the
# fleet table costs exactly what it cost before.
#
# Emits key=value lines:
#     state=current|modified|unverified|absent
#     stamp=<the ~/duty/VERSION first line>
#     recorded=<the stamp the engine manifest was recorded at>
#     path=<modified|added|removed> <relpath>     (--paths, when modified)
#
# key=value rather than one delimited record on purpose: a TAB-joined line read
# back with `read -r a b c` collapses an empty field into the next one, and the
# empty field here — `recorded=` on an unverified box — is the common case
# until the fleet has upgraded once.
engine_report() {
  local name="$1" paths="${2:-}"
  # shellcheck disable=SC2016  # $HOME must expand INSIDE the box
  bxn "$name" '
    if [ -x "$HOME/duty/bin/engine-manifest.sh" ]; then
      "$HOME/duty/bin/engine-manifest.sh" --report '"$paths"'
    else
      # An engine installed before content stamping ships no tool to compute
      # an engine manifest and recorded none. That is UNVERIFIED, never
      # modified: a fleet that reads modified everywhere on the day this lands
      # has learned that the word means nothing. One upgrade cures it.
      if [ -s "$HOME/duty/VERSION" ]; then echo state=unverified; else echo state=absent; fi
      echo "stamp=$(head -1 "$HOME/duty/VERSION" 2>/dev/null)"
      echo recorded=
    fi
  ' 2>/dev/null | tr -d '\r' || true
}

# report_field KEY REPORT — one value out of an engine_report or rig_report
# capture. The `^` is what makes rig_report's `rig:` namespace real rather than
# decorative: unanchored, a plain `schema` would be answered by `rig:schema=1`,
# and the namespace it was added to provide would be gone. Keeping rig's two
# provenance PAIRS apart is a different discipline and lives at the call sites
# — ask for the whole key (`rig:converged_at`), never for the family (`.*_at=`),
# because /etc/rig/manifest carries `bootstrapped_at=` two lines above
# `converged_at=` and a family read answers with the first one it meets.
report_field() { printf '%s\n' "$2" | sed -n "s/^$1=//p" | head -1; }

# The marker that lets the session budget (#464 D7) ride along with the detail
# view's duty-log read instead of buying a round trip of its own. See
# status_probe: #221 fixed the detail view's cost at THREE execs and
# fleet-floor/test/cli.sh asserts the number, so a fourth question is a
# different and more expensive change than the one D7 asked for.
STATUS_PROBE_MARK="::crew-budget-end::"
# The bounded tick-health report rides in the same detail-view exec (#484).
STATUS_HEALTH_MARK="::crew-health-end::"
# The second section boundary in that same one exec: the box vitals record
# (#483) rides between the budget and the duty-log tail. Still THREE round
# trips — #221's budget is a count of execs, not of questions, and this is one
# more line in the exec already being made.
STATUS_VITALS_MARK="::crew-vitals-end::"

# vitals_finding RAW — `name:k=v,k=v` -> `name: k=v, k=v`.
#
# Byte-for-byte what floor.units._vitals_finding produces, because the finding
# an operator reads on the console and the finding they read here have to be
# one string: a reworded finding is a finding nobody can grep the log for.
vitals_finding() {
  local name="${1%%:*}" detail="${1#*:}"
  if [ "$detail" = "$1" ] || [ -z "$detail" ]; then printf '%s\n' "$name"; return 0; fi
  printf '%s: %s\n' "$name" "${detail//,/, }"
}

# vitals_rows RECORD — one box vitals record as `<label><TAB><text>` rows.
#
# THIS FUNCTION IS HALF OF A CONTRACT WITH fleet-floor/index.html. #483's
# acceptance criterion is that `crew status` and the floor render the same
# record and CANNOT disagree, and two readers in two languages only hold that
# if the strings are pinned rather than each side owning a phrase-book. So the
# labels and the text here are exactly what `boxVitalsRows` builds, and
# fleet-floor/test/cli.sh drives ONE captured record through both and asserts
# the outputs are identical. Change a word here and that test reds until the
# page says the same word.
#
# Nothing is measured, converted or re-derived: the tick measured it, this
# quotes it. Figures stay in the MiB the probe wrote — a friendlier `5.8 GiB`
# on one reader and `5948 MiB` on the other is precisely the disagreement the
# criterion forbids, wearing a courtesy.
#
# A row is emitted only when every field it needs is on the record. D6 is
# per-field degradation, so a box whose `free` failed has no memory row rather
# than a row of dashes, which would read as a measurement of nothing.
vitals_rows() {
  local record="${1:-}"
  case "$record" in "VITALS ts="*) : ;; *) return 0 ;; esac
  local -A f=()
  local -a parts=() findings=()
  local series="" tok key val
  # `read -ra`, never `for tok in $record`: the record is unquoted box output,
  # and word-splitting it in a for-loop would also GLOB it — one `*` in a
  # future field and the reader starts listing the working directory.
  read -ra parts <<<"$record"
  for tok in "${parts[@]}"; do
    key="${tok%%=*}"; val="${tok#*=}"
    if [ "$key" = "$tok" ]; then continue; fi   # a bare token is not a field
    if [ -z "$val" ]; then continue; fi         # an empty value is an ABSENCE
    case "$key" in
      finding) findings+=("$(vitals_finding "$val")") ;;
      disk_series) series="$val" ;;
      *) f["$key"]="$val" ;;
    esac
  done

  # `${x:+ suffix}` and not a command substitution: an optional half of a row
  # is a string operation, and buying a subshell per row for it would also put
  # every one of these behind `set -e` semantics that have nothing to do with
  # what is being asked.
  if [ -n "${f[cores]:-}" ]; then
    printf 'Cores\t%s%s\n' "${f[cores]}" "${f[load1]:+ · load1 ${f[load1]}}"
  fi
  if [ -n "${f[mem_total_mb]:-}" ] && [ -n "${f[mem_avail_mb]:-}" ]; then
    printf 'Memory\t%s of %s MiB available%s\n' "${f[mem_avail_mb]}" "${f[mem_total_mb]}" \
      "${f[mem_shared_mb]:+ · ${f[mem_shared_mb]} MiB shared}"
  fi
  if [ -n "${f[disk_total_mb]:-}" ] && [ -n "${f[disk_used_mb]:-}" ] &&
     [ -n "${f[disk_pct]:-}" ]; then
    printf 'Disk\t%s of %s MiB used · %s%%\n' \
      "${f[disk_used_mb]}" "${f[disk_total_mb]}" "${f[disk_pct]}"
  fi
  # Always BOTH numbers, never a derived "swap is fine". The pair IS the
  # finding: 0 active beside 12288 configured is a swapfile holding a quarter
  # of the disk and doing nothing, and either number alone looks explicable.
  if [ -n "${f[swap_active_mb]:-}" ] && [ -n "${f[swap_configured_mb]:-}" ]; then
    printf 'Swap\t%s MiB active of %s MiB configured\n' \
      "${f[swap_active_mb]}" "${f[swap_configured_mb]}"
  fi
  # D5 — the backfilled series, so the disk history starts where the box did.
  # Purely historical: the live reading is the Disk row above, and splicing the
  # two into one arrow would put a figure measured this second on the end of a
  # series read out of a log.
  if [ -n "$series" ]; then
    local -a points=() good=()
    local p st pc span noun
    IFS=',' read -ra points <<<"$series"
    for p in "${points[@]}"; do
      case "$p" in *@*) ;; *) continue ;; esac
      st="${p%@*}"; pc="${p##*@}"
      if [ -z "$st" ]; then continue; fi
      case "$pc" in ''|*[!0-9]*) continue ;; esac
      good+=("$st@$pc")
    done
    if [ "${#good[@]}" -gt 0 ]; then
      p="${good[0]}"
      if [ "${#good[@]}" -gt 1 ]; then
        span="${p##*@}% → ${good[$(( ${#good[@]} - 1 ))]##*@}%"
        noun="boot readings"
      else
        span="${p##*@}%"
        noun="boot reading"
      fi
      printf 'Disk since\t%s · %s over %s %s\n' "${p%@*}" "$span" "${#good[@]}" "$noun"
    fi
  fi
  if [ -n "${f[platform]:-}" ]; then
    printf 'Platform\t%s%s\n' "${f[platform]}" "${f[os]:+ · ${f[os]}}"
  fi
  local finding
  for finding in ${findings[@]+"${findings[@]}"}; do
    printf 'Finding\t%s\n' "$finding"
  done
}

# rig_report NAME — ONE exec: did rig's tenant bootstrap converge this box, and
# which rig did it (#220). Read BEFORE hiring, which is the whole point — every
# other column crew has (GH, VENDOR, ENGINE) is derived through the engine, and
# the engine does not exist until hire, so for exactly the window in which
# convergence is the only thing that matters every existing signal reads
# `unknown`.
#
# Two files, because rig writes two and they answer different questions. Both
# shapes below are quoted from a real rig-converged tenant box (this one, rig
# 0.3.2-dev), not inferred from rig's source:
#
#     /etc/rig/role      role=claude-box tenant=yes host=no
#     /etc/rig/manifest  schema=1
#                        bootstrapped_by=0.3.2-dev
#                        bootstrapped_at=2026-08-01T12:31:11Z
#                        converged_by=0.3.2-dev
#                        converged_at=2026-08-01T12:31:11Z
#
# `/etc/rig/role` is what the box IS — ONE line of space-separated key=value,
# written only after the tenant bootstrap converged — and `/etc/rig/manifest`
# is what BUILT it, key=value PER LINE. The marker decides the verdict; the rig
# manifest only enriches the report, because a marker with no rig manifest
# beside it is a box converged by a rig older than that file, which is old, not
# broken.
#
# Both are 0644, so the read takes no `sudo` and must not grow one: a `sudo` in
# a non-interactive `box exec` is itself a way to turn a converged box into a
# false INCOMPLETE.
#
# Emits key=value lines:
#     probe=ok                      (always, when the box answered at all)
#     marker=<the marker's first line>          (omitted when absent)
#     rig:<k>=<v>                   one per /etc/rig/manifest line (omitted when absent)
#
# The box side does no INTERPRETING — it cats the two files and namespaces the
# provenance one under `rig:`, and every semantic read happens back here through
# report_field. That split is deliberate: the box side of an exec is the half
# no offline test can reach (a stub intercepts the whole script and answers for
# it), so anything that decides a meaning has to sit on this side of it or it
# ships unexercised. The `rig:` namespace says whose keys those are and keeps a
# future rig manifest key from answering for one of crew's own report keys.
#
# `probe=ok` is the load-bearing line and not a decoration: without it an
# unreachable box and a converged-but-markerless one both capture as the empty
# string, and the spec's rule 5 is that those two must never collapse — the
# failure this closes is a broken box passing for a healthy one, so the
# ambiguous case has to be nameable. `|| true` for the same reason it is on
# box_state, box_agent and engine_report: an unreachable box must degrade to a
# verdict, never kill the caller under `set -e`.
rig_report() {
  # shellcheck disable=SC2016  # the substitutions must run INSIDE the box
  bxn "$1" '
    echo probe=ok
    if [ -r /etc/rig/role ]; then
      printf "marker=%s\n" "$(head -n1 /etc/rig/role 2>/dev/null)"
    fi
    if [ -r /etc/rig/manifest ]; then
      sed "s|^|rig:|" /etc/rig/manifest 2>/dev/null
    fi
  ' 2>/dev/null | tr -d '\r' || true
}

# convergence_of REPORT — the verdict from a rig_report capture:
#
#     converged   the marker is there and names an agent tenant
#     incomplete  the box answered and rig never converged it
#     unknown     the box did not answer, so nothing is known
#
# `unknown` is NOT converged. That is rule 5 of #220's spec and it is the whole
# safety property: the defect being closed is a broken box reading as a healthy
# one, so the case crew cannot see into must refuse rather than proceed.
#
# The tenant test is FIELD-ANCHORED, never a substring — the marker is one line
# of space-separated key=value fields, and rig's own root_door_of learned this
# the hard way on rig#77, where an unanchored pattern let `root-door=closedish`
# resolve as `closed` and pass the one gate that authorizes an irreversible
# act. Hiring is crew's irreversible act. Whitespace is normalised first so a
# hand-edited marker using tabs is read the same way rather than silently
# failing to match.
#
# BOTH halves of #220's pinned rule are required — a non-empty `role=` AND
# `tenant=yes`. rig writes the two in one line, so a marker carrying one and
# not the other is a box it was interrupted partway through converging, and
# mid-convergence is exactly what this refuses.
convergence_of() {
  local report="$1" marker
  grep -qx 'probe=ok' <<<"$report" || { printf 'unknown\n'; return 0; }
  marker="$(report_field marker "$report")"
  [ -n "$marker" ] || { printf 'incomplete\n'; return 0; }
  case "$(marker_fault "$marker")" in
    "") printf 'converged\n' ;;
    *)  printf 'incomplete\n' ;;
  esac
}

# marker_fault MARKER — empty when the marker line names a converged agent
# tenant, otherwise the one clause saying which half of it is wrong.
#
# ONE reader, because the verdict and the reason must never disagree about a
# marker: a row reading INCOMPLETE beside a detail naming nothing missing is a
# refusal an operator cannot act on, and two copies of a field-anchored parse
# is how that starts.
marker_fault() {
  local padded role
  padded=" ${1//[[:space:]]/ } "
  case "$padded" in
    *" role="*) role="${padded##* role=}"; role="${role%% *}" ;;
    *) role="" ;;
  esac
  if [ -z "$role" ]; then
    printf '/etc/rig/role carries no role= field (%s) — the marker is half-written\n' "$1"
    return 0
  fi
  case "$padded" in
    *" tenant=yes "*) : ;;
    *) printf '/etc/rig/role names a machine role (%s), not an agent tenant\n' "$1" ;;
  esac
}

# convergence_detail REPORT — what is missing, in one clause, for the operator
# who has to fix it. The causes take different actions — reach the box, run the
# bootstrap, look at a marker that is there and wrong — so collapsing them into
# "not converged" would throw away the only part of this that is actionable.
convergence_detail() {
  local report="$1" marker
  grep -qx 'probe=ok' <<<"$report" ||
    { printf 'the box did not answer: /etc/rig/role could not be read\n'; return 0; }
  marker="$(report_field marker "$report")"
  if [ -z "$marker" ]; then
    printf 'no /etc/rig/role marker: rig bootstrap never converged this box, so its vendor CLI was never installed\n'
  else
    marker_fault "$marker"
  fi
}

# convergence_recovery NAME AGENT — the commands that fix it, which are the
# ones crew's OWN mint runs (shared/lib/box-mint.sh). crew's job here is to
# stop advising `crew hire` and start advising this.
#
# It used to say these were "the three commands `box` itself prints when the
# bootstrap hook fails". box 0.10.0 retired the agent templates and their
# bootstrap hook, and what box prints now is its own retirement refusal, which
# teaches a blank `box new` and then "converge it yourself inside
# `box root <box>`". The premise went with the templates (#700).
#
# THE DOOR IS `box root`, NEVER `box shell` PLUS `sudo` (#700). This is not a
# preference between two working paths: one of them does not exist. box's one
# tenant seed creates the tenant UNPRIVILEGED and calls the absence of a
# `sudo:` line deliberate in as many words (templates/tenant/user-data.yaml,
# box#177 ruled on box#176), and rig's own commands/bootstrap-tenant.sh
# requires root and names the same door. `box shell` enters as that tenant, so
# `sudo rig bootstrap …` fails before it starts — shared/lib/box-mint.sh:50
# says so about the identical spelling. `box root` authorizes through the
# HOST's incus socket and needs no sudoers entry in the guest; it is the door
# the mint itself uses and the one box's refusal teaches, so this makes three
# surfaces agree rather than inventing a fourth answer.
#
# RIG MAY NOT BE IN THE GUEST AT ALL, and this prints in exactly the state
# where that is possible (#700). Under #679 D4 crew installs rig from inside
# the root door as step 2 of the mint, so a mint that failed at that step
# leaves a box with no rig binary — and convergence_detail, which reads the
# /etc/rig/role marker, cannot tell that apart from a box where rig IS present
# and `rig bootstrap` merely failed. A recovery printed for both states has to
# be correct in both, so it is written to the weaker one: it supplies rig when
# absent exactly as box_mint_converge_script does, and that clause is a no-op
# when rig is there. The pin is platform.sh's declaration and not a literal,
# for the same reason the mint's is — a mint is not the place to take a lottery
# ticket on another tool's release.
#
# The URL and the pin are duplicated from the mint's heredoc rather than shared
# through a variable, because this is a human-readable line printed into three
# layouts — one of them inline inside a table note — and a script does not fit
# there (#700 D2). What keeps the two from drifting is not care: it is the
# cross-reader guard in shared/test/cli-host.sh, which renders both and reds when
# they name a different door, a different rig supply or a different bootstrap.
#
# An off-roster box names no agent, and the recovery is still worth printing —
# it renders the tenant as `<agent>-box` rather than a malformed `-box`, which
# is a placeholder an operator can fill in rather than a command that would
# fail if pasted.
convergence_recovery() {
  local name="$1" agent="${2:-}"
  printf 'box root %s → command -v rig >/dev/null || curl -fsSL https://raw.githubusercontent.com/heavy-duty/rig/main/install.sh | RIG_REF=%s bash → rig bootstrap %s-box → box snapshot %s bootstrapped\n' \
    "$name" "$CREW_PLATFORM_RIG_MIN" "${agent:-<agent>}" "$name"
}

# hired_at NAME — the raw first-line engine stamp, if any. Keep this raw for
# status and provenance; comparisons go through stamp_version below.
hired_at() { report_field stamp "$(engine_report "$1")"; }

# is_engine_version STRING — is this an engine version and not merely a
# nonempty string? ONE definition, because there are now two readers: the stamp
# parser below, and `crew reset`'s check that a recorded checkpoint version can
# be compared with a box's at all. Two copies of this shape would drift, and
# the direction it would drift in is a version that one side accepts and the
# other refuses — which is exactly the disagreement #589 D5 is about.
is_engine_version() { # STRING
  [[ "${1:-}" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[A-Za-z0-9][A-Za-z0-9.-]*)?$ ]]
}
# stamp_version STAMP — print the version from a current-format stamp.
# SHA-only legacy stamps deliberately fail to parse: they still prove the box
# is hired, but cannot compare equal to a version and therefore re-bake once.
stamp_version() {
  local stamp="${1:-}" version
  case "$stamp" in
    crew@*) version="${stamp#crew@}"; version="${version%% *}" ;;
    *) return 1 ;;
  esac
  if is_engine_version "$version"; then
    printf '%s\n' "$version"
  else
    return 1
  fi
}

# vendor_probe NAME AGENT — run the agent profile's bot_cli_probe inside the
# box, shipping the profile over stdin (works on unhired boxes too).
vendor_probe() {
  box_in "$1" -- bash -lc \
    'cat >/tmp/.crew-agent-probe.conf; source /tmp/.crew-agent-probe.conf; bot_cli_probe' \
    <"$(agent_conf "$2")" >/dev/null 2>&1
}

# auth_from_flow NAME — the box's credential state as the DUTY ENGINE last
# observed it, in one exec of pure local file reads. Echoes thirteen fields:
#
#     <gh-state> <vendor-state> <tick-age-seconds-or--1> <armed> <paused>
#     <suppression-age-or--1> <lane-or--> <repo#pr@head-or-->
#     <log-present> <session-active> <lock-age-or--1>
#     <session-kind-or--> <session-ceiling-seconds-or--1>
#
# The last two are the in-flight `SESSION START`'s own `kind=` and `timeout=`,
# and they are APPENDED for the reason the field order already had one: a field
# added at the end cannot push an existing one off the line a caller `read`s,
# which is how the #189 count bug shipped. They cost nothing — the line they
# come off is already inside the 600-line tail this function already takes, and
# already matched by the awk pass below. Nothing new is fetched and there is no
# second `box exec`.
#
# They exist because `crew status` and the floor must grade one lock the same
# way. The floor measures a held lock against the ceiling the running session
# declared on its own record (#610); a CLI firing at a fleet-wide constant
# called a `build` forty minutes into its governed 3600s STUCK while the floor
# called it healthy, in front of the same operator, about the same box (#624).
# The ceiling is read off the WIRE and never out of `shared/conf/roles/*.conf`:
# those are the box's files, the box already states its own ceiling on the
# record, and a host-side copy is a second source of truth that drifts on the
# first role edit.
#
# `armed` and `paused` are crontab line COUNTS, read with probe.sh's own
# patterns, so `crew status` and the floor answer "is this box armed?" from
# one source instead of two (#189: the floor called every unarmed box SILENT,
# and the CLI could not answer the question at all).
#
# where a state is flowing | waiting | stale | missing | unknown, the same
# vocabulary fleet-floor's probe.sh emits — including `stale`, which is the
# difference between an engine that is INSTALLED and one that is RUNNING.
# VERSION alone proves only the first, so a disarmed box with a dead token
# reported `flowing` until this required a recent tick too. `waiting` splits
# the never-ticked box back out of `stale`: it has not STOPPED ticking, it has
# not STARTED (#265).
#
# The box reports the tick AGE and this host applies the rule, exactly as the
# floor does with probe.sh's ::tickage. A threshold baked into the in-box
# script would be a third copy of a number floor.py derives from TICK_S, and
# the drill asserts these two readers agree — so a drift here fails it for a
# reason nobody would connect to a constant.
#
# This deliberately does NOT call `gh auth status` or bot_cli_probe. Those
# reach the network, and — more importantly — they are a SECOND source of
# truth. `rehearsal-app.sh` asserts the floor and this CLI agree about every
# box, on the grounds that a disagreement means one of them is lying to an
# operator; that only holds while both read the same evidence. When the floor
# stopped polling credentials and started reading what the engine records,
# leaving `crew status` probing live would have manufactured exactly the
# disagreement the drill exists to catch — a box whose token died four
# minutes ago reading MISSING here and `flowing` there.
#
# Live probing survives where it belongs: `crew hire` and the boot gate pay
# for certainty once, at the moment someone is standing there to fix it.
auth_from_flow() {
  # shellcheck disable=SC2016  # $HOME and $svc must expand INSIDE the box
  bxn "$1" '
    for svc in gh vendor; do
      if [ -s "$HOME/duty/.auth-fail.$svc" ]; then printf "missing "
      elif [ ! -s "$HOME/duty/VERSION" ]; then printf "unknown "
      else printf "nofail "; fi
    done
    age=-1; log_timestamped=0; session_active=0; lockage=-1
    session_kind=-; session_ceiling=-1
    if [ -r "$HOME/duty/duty.log" ]; then
      log_tail="$(tail -n 600 "$HOME/duty/duty.log")"
      ts="$(printf "%s\n" "$log_tail" | grep -oE "^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z" | tail -1)"
      if [ -n "$ts" ]; then
        log_timestamped=1
        age=$(( $(date -u +%s) - $(date -u -d "$ts" +%s 2>/dev/null || echo 0) ))
      fi
      # Match floor.units.derive_sessions: END pops the newest unmatched START,
      # and an orphan older than six hours is a crashed session, not live work.
      #
      # `kind=` and `timeout=` are SCANNED, never counted off as fields, for
      # the reason floor.units gives about RE_END: the engine appends new
      # tokens to this line (holder=, sid=), so a reader that assumed a
      # position would break on the next one. `timeout=` is also OPTIONAL —
      # absent on every line an engine older than #538 wrote — and a line
      # carrying none must leave the ceiling at -1 rather than at a guess.
      # Both are carried per depth, so the pop above discards the popped
      # session'\''s numbers with its timestamp instead of leaking them upward.
      session_flow="$(printf "%s\n" "$log_tail" | awk "
        / SESSION END / { if (depth > 0) depth--; next }
        / SESSION START / { depth++; started[depth]=substr(\$0, 1, 20)
          k = \"-\"
          if (match(\$0, / kind=[^ ]+/)) k = substr(\$0, RSTART + 6, RLENGTH - 6)
          c = -1
          if (match(\$0, / timeout=[0-9]+s/) &&
              (RSTART + RLENGTH > length(\$0) || substr(\$0, RSTART + RLENGTH, 1) == \" \"))
            c = substr(\$0, RSTART + 9, RLENGTH - 10)
          kinds[depth] = k; ceilings[depth] = c
        }
        END { if (depth > 0) print started[depth], kinds[depth], ceilings[depth] }
      ")"
      if [ -n "$session_flow" ]; then
        read -r session_start session_kind session_ceiling <<<"$session_flow"
        session_kind="${session_kind:--}"; session_ceiling="${session_ceiling:--1}"
        session_epoch="$(date -u -d "$session_start" +%s 2>/dev/null || echo 0)"
        case "$session_epoch" in
          ""|*[!0-9]*) : ;;
          *) [ $(( $(date -u +%s) - session_epoch )) -lt 21600 ] && session_active=1 ;;
        esac
        # Past that bound the floor has no session at all — `cur` is None, so
        # it holds no kind and no ceiling. Say the same thing on the wire
        # rather than emitting a dead START'\''s numbers and relying on every
        # future reader to gate them: an inertly wrong field is a second
        # source of truth that happens to be unread, and this helper exists
        # to refuse those. Nothing rendered moves — `cmd_status` already
        # gates on session_active — which is what makes it safe to state.
        [ "$session_active" = 1 ] || { session_kind=-; session_ceiling=-1; }
      fi
    fi
    if [ -r "$HOME/duty/.duty.lock.since" ]; then
      lock_since="$(cat "$HOME/duty/.duty.lock.since" 2>/dev/null || echo)"
      case "$lock_since" in ""|*[!0-9]*) : ;; *) lockage=$(( $(date +%s) - lock_since )) ;; esac
    fi
    # Live tick.sh crontab lines. The pattern is probe.sh'\''s ::cron pattern
    # CHARACTER FOR CHARACTER, and it has to stay that way: this helper exists
    # because a CLI and a floor holding private sources of truth disagree in
    # front of an operator, and a private PATTERN is that defect wearing a
    # smaller hat — a box would read armed here and disarmed there.
    #
    # NO `||` guard, and that is deliberate. grep -c PRINTS the count and then
    # exits 1 when it is zero; `|| echo 0` appends a SECOND zero on a new line,
    # which pushes every later field off the line the caller reads. It shipped
    # that way for one review round: a paused box emitted "… 0\n0 1", `read`
    # saw only line 1, and the operator was told to `crew hire` a box they had
    # just paused — the precise outcome the comment below claims to prevent.
    # Nothing here runs under `set -e`, so the exit status is inert; the count
    # on stdout is the whole answer. probe.sh carries no guard either, which is
    # what makes the CHARACTER FOR CHARACTER claim above true.
    armed="$(crontab -l 2>/dev/null | grep -cE "^[^#].*tick\.sh")"
    # Both counts, because "not armed" has two causes with two different fixes:
    # the console'\''s Pause comments the line out (resume it), and an unarmed
    # box never had one (crew hire it). Telling an operator to re-hire a box
    # they paused thirty seconds ago is worse than saying nothing.
    paused="$(crontab -l 2>/dev/null | grep -cE "^#[[:space:]]*CREW-FLOOR-PAUSED")"
    sw=0; sk=-; sid=-
    for sf in "$HOME"/duty/.builder-suppressed.*; do
      [ -f "$sf" ] || continue
      IFS="$(printf "\t")" read -r when kind key <"$sf" 2>/dev/null || continue
      case "$when" in ""|*[!0-9]*) continue ;; esac
      [ -n "$kind" ] && [ -n "$key" ] || continue
      if [ "$sw" -eq 0 ] || [ "$when" -lt "$sw" ]; then sw="$when"; sk="$kind"; sid="$key"; fi
    done
    if [ "$sw" -gt 0 ]; then sage=$(( $(date +%s) - sw )); else sage=-1; fi
    printf "%s %s %s %s %s %s %s %s %s %s %s\n" \
      "$age" "$armed" "$paused" "$sage" "$sk" "$sid" \
      "$log_timestamped" "$session_active" "$lockage" \
      "$session_kind" "$session_ceiling"
    printf "\n"
  ' 2>/dev/null | tr -d '\r'
}

status_duration() {
  local age="${1:-0}"
  if [ "$age" -ge 3600 ]; then
    printf '%dh %02dm\n' "$(( age / 3600 ))" "$(( age % 3600 / 60 ))"
  elif [ "$age" -ge 60 ]; then
    printf '%dm\n' "$(( age / 60 ))"
  else
    printf '%ds\n' "$age"
  fi
}

# host_report_tsv — one row per box this account can see:
#   box state cpu memory disk member want_cpu want_memory want_disk want_source
# member is yes for a line on this fleet's roster; the want columns are "-"
# for any other box.
host_report_tsv() {
  local b state cpu mem disk member wc wm wd src
  # fd 3, not stdin: every `box` call below could drain a stdin loop (#48).
  while read -r b <&3; do
    [ -n "$b" ] || continue
    state="$(box_state "$b")"
    read -r cpu mem disk <<<"$(size_carried "$b")"
    member=no wc=- wm=- wd=- src=-
    if read -r wc wm wd src < <(member_size_want "$b" 2>/dev/null); then member=yes
    else wc=- wm=- wd=- src=-; fi
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$b" "$state" "$cpu" "$mem" "$disk" "$member" "$wc" "$wm" "$wd" "$src"
  done 3< <(box_names)
}

cmd_host() {
  local json=0 rows cpus mt ma pool pt pu pn caps
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --json) json=1; shift ;;
      *) usage_error "unknown argument '$1' (usage: $(synopsis_of host))" ;;
    esac
  done
  need_box
  rows="$(host_report_tsv)"
  cpus="$(host_cpus)"; mt="$(host_mem_bytes total)"; ma="$(host_mem_bytes available)"
  pool="$(host_pool_bytes)"; read -r pt pu pn <<<"$pool"
  caps="$(host_grant_caps)"
  if [ "$json" -eq 1 ]; then
    # The disk reading never costs the host reading (#993): the last survey
    # a host pass wrote (cheap — no incus, no box asked again), and null when
    # there is none or it does not read as JSON. `crew disk --json` is live.
    local disk; disk="$(disk_survey_last 2>/dev/null)" || disk=null
    [ -n "$disk" ] && jq -e . >/dev/null 2>&1 <<<"$disk" || disk=null
    # Deep sleepers (#993 B2): [{box, since, reason, idle_seconds}], [] when none.
    local asleep; asleep="$(sleep_json 2>/dev/null)"; jq -e 'type == "array"' >/dev/null 2>&1 <<<"$asleep" || asleep='[]'
    # A deep sleep that failed or a wake that diverged (#993 r2):
    # [{box, kind, since, reason, retry_at}], [] when none.
    local strouble; strouble="$(sleep_trouble_json 2>/dev/null)"; jq -e 'type == "array"' >/dev/null 2>&1 <<<"$strouble" || strouble='[]'
    jq -n --arg rows "$rows" --argjson disk "$disk" --argjson asleep "$asleep" --argjson strouble "$strouble" --argjson cpus "${cpus:-0}" --argjson mt "${mt:-0}" --argjson ma "${ma:-0}" \
      --arg pt "${pt:-}" --arg pu "${pu:-}" --arg pn "${pn:-}" --arg caps "$caps" '
      def bytes: if . == null or . == "?" or . == "-" then null else
        (capture("^(?<n>[0-9]+)(?<u>[A-Za-z]*)$") // null) as $m
        | if $m == null then null else ($m.n | tonumber) * ({"":1,"B":1,"KiB":1024,"MiB":1048576,"GiB":1073741824,"TiB":1099511627776,"kB":1000,"KB":1000,"MB":1000000,"GB":1000000000,"TB":1000000000000}[$m.u] // null) end end;
      def num: if . == null or . == "?" or . == "-" then null else (tonumber? // null) end;
      ($rows | split("\n") | map(select(length > 0) | split("\t")
        | {box: .[0], state: .[1], cpu: (.[2]|num), memory: .[3], disk: .[4],
           memory_bytes: (.[3]|bytes), disk_bytes: (.[4]|bytes), member: (.[5] == "yes"),
           want: (if .[5] == "yes" then {cpu: (.[6]|num), memory: .[7], disk: .[8], source: .[9]} else null end)}
        | .pending = (.want != null and (.cpu != .want.cpu or .memory_bytes != (.want.memory|bytes) or .disk_bytes != (.want.disk|bytes))))) as $boxes
      | ($caps | split(" ")) as $c
      | {host: {cpus: $cpus, memory_bytes: $mt, memory_available_bytes: $ma,
                pool: (if $pt == "" then null else {name: $pn, total_bytes: ($pt|tonumber), used_bytes: ($pu|tonumber)} end),
                grant: {cpu: ($c[0]|num), memory_bytes: ($c[1]|bytes), disk_bytes: ($c[2]|bytes)}},
         presets: {s: {cpu: 2, memory: "4GiB", disk: "30GiB"}, m: {cpu: 4, memory: "8GiB", disk: "60GiB"},
                   l: {cpu: 8, memory: "16GiB", disk: "120GiB"}, xl: {cpu: 16, memory: "32GiB", disk: "240GiB"}},
         boxes: ($boxes | map(.box as $b | .asleep = any($asleep[]; .box == $b)
                 | .sleep_trouble = ([$strouble[] | select(.box == $b)] | first // null))),
         disk: $disk,
         asleep: $asleep,
         sleep_trouble: $strouble,
         allotted: {all: {cpu: ([$boxes[].cpu // 0] | add // 0), memory_bytes: ([$boxes[].memory_bytes // 0] | add // 0), disk_bytes: ([$boxes[].disk_bytes // 0] | add // 0)},
                    running: {cpu: ([$boxes[] | select(.state == "running") | .cpu // 0] | add // 0), memory_bytes: ([$boxes[] | select(.state == "running") | .memory_bytes // 0] | add // 0)}}}'
    return 0
  fi
  local ac=0 am=0 ad=0 rc=0 rm=0 b st c m d mem wc wm wd src pend
  echo "host: $cpus cpu · memory $(size_human "$mt") ($(size_human "$ma") available)$( [ -n "$pt" ] && echo " · pool $pn $(size_human "$pt") ($(size_human "$pu") used)" || echo " · pool: not readable from this account")"
  read -r c m d <<<"$caps"
  if [ "$c$m$d" != "---" ]; then echo "grant caps (this account's project): cpu $c · memory $m · disk $d"; fi
  echo
  printf '  %-26s %-8s %4s %8s %8s  %s\n' box state cpu memory disk "its line asks"
  while IFS=$'\t' read -r b st c m d mem wc wm wd src; do
    [ -n "$b" ] || continue
    pend=""
    if [ "$mem" = yes ]; then
      if size_same "$c $m $d" "$wc $wm $wd"; then pend="the same ($([ "$src" = line ] && echo "size=$(size_spec_of "$wc" "$wm" "$wd")" || echo "role default"))"
      else pend="$wc cpu / $wm / $wd — PENDING, applies at its next restart"; fi
    else pend="(not on this fleet's roster)"; fi
    printf '  %-26s %-8s %4s %8s %8s  %s\n' "$b" "$st" "$c" "$m" "$d" "$pend"
    [[ "$c" =~ ^[0-9]+$ ]] && ac=$((ac + c))
    am=$((am + $(size_bytes "$m" 2>/dev/null || echo 0)))
    ad=$((ad + $(size_bytes "$d" 2>/dev/null || echo 0)))
    if [ "$st" = running ]; then
      [[ "$c" =~ ^[0-9]+$ ]] && rc=$((rc + c))
      rm=$((rm + $(size_bytes "$m" 2>/dev/null || echo 0)))
    fi
  done <<<"$rows"
  echo
  echo "allotted, every box:  cpu $ac of $cpus · memory $(size_human "$am") of $(size_human "$mt") · disk $(size_human "$ad")$( [ -n "$pt" ] && echo " of a $(size_human "$pt") pool")"
  echo "allotted, running:    cpu $rc · memory $(size_human "$rm") of $(size_human "$mt")"
  echo "(allotted is not used: incus reserves neither a VM's memory nor its disk up front, so the sums can pass the host; memory is the one that kills — a host out of it OOM-kills qemu)"
  # What the pool holds beside what the boxes use (#993): the gap is the
  # line to read — a figure no instance accounts for.
  echo
  local last; last="$(disk_survey_last 2>/dev/null)"
  if [ -n "$last" ]; then
    disk_report "$last" 2>/dev/null | head -3 || true
    echo "  (the last host pass's survey, at $(jq -r '.at | todate' <<<"$last" 2>/dev/null); crew disk reads it now)"
  else
    echo "disk — no survey yet (the host tick writes one each pass; crew disk reads it now)"
  fi
}

cmd_status() {
  max_args status 1 "$@"
  need_box
  fallback_banner
  # #831: a host with no fleet has no members to read — not the examples'.
  if no_fleet_yet; then return 0; fi
  if [ -n "${1:-}" ]; then
    local b="$1" engine
    # A box that does not exist is a FAILURE, not an empty report (#97). The
    # old form printed "(unreachable)" and returned 0, so `crew status x ||
    # alert` could never fire and a typo'd box name read exactly like a box
    # that was merely down. Same shape as cmd_hire's existing check, and the
    # same exit code: the world is not ready, so 1 rather than 2.
    #
    # Deliberately narrow: a box that EXISTS but does not answer keeps
    # printing "(unreachable)" and returning 0, because stopped is a normal
    # state that `crew status` with no argument reports without complaint.
    box_exists "$b" || die "no box named '$b' — 'crew status' lists the roster"
    echo "== $b"
    echo "host: $(crew_version)"
    # The same single exec the table makes, asked for its paths as well: this
    # is the view an operator opens after the table shouted MODIFIED, so it is
    # where the file list belongs. Still one round trip, not two.
    local report state recorded
    report="$(engine_report "$b" --paths)"
    engine="$(report_field stamp "$report")"
    state="$(report_field state "$report")"
    recorded="$(report_field recorded "$report")"
    case "$state" in
      absent) echo "engine: not hired (no engine)" ;;
      '')     echo "engine: unknown — the box did not answer" ;;
      *)      echo "engine: $engine" ;;
    esac
    # Observed peak memory (#761): the figure a role's BOX_MEMORY is sized by,
    # from the store's sessions, beside what the box was minted with.
    local peak_row
    # A read never creates the store (cli-store pins it): no file, no line.
    if [ -f "$(store_file)" ] && peak_row="$(store_py peaks --box "$b" --since 7d 2>/dev/null | head -1)" && [ -n "$peak_row" ]; then
      read -r _ peak_kib peak_n <<<"$peak_row"
      case "$peak_kib" in -|'') echo "peak memory: no session reported one in 7d" ;;
        *) echo "peak memory: $((peak_kib / 1024)) MiB over $peak_n session(s) in 7d (store) — minted with $(box_memory_of "$b")" ;; esac
    fi
    # Its disk, the snapshots holding pool space, and its last trim (#993).
    disk_status_box "$b" 2>/dev/null || true
    if sleep_is_asleep "$b"; then
      local _sl_since _sl_why _sl_idle
      read -r _sl_since _sl_why _sl_idle <<<"$(sleep_line "$b")"
      echo "deep sleep: asleep since $(date -u -d "@$_sl_since" +%Y-%m-%dT%H:%MZ 2>/dev/null || echo '?') ($_sl_why, idle $(sleep_human "${_sl_idle:-0}") then) — its disk is back to $RESET_LABEL and its memory held in the store; it wakes on its next work"
    fi
    [ -z "$(restage_note "$b")" ] || echo "re-stage: $(restage_note "$b")"
    if sleep_diverged "$b"; then
      echo "deep sleep: DIVERGED — its last wake found it had run without its memory (the store's is kept and held); crew disk restore-superseded $b"
    fi
    if [ -s "$(sleep_dir)/failed/$b" ]; then
      local _sf_at _sf_why _sf_hold
      read -r _sf_at _sf_why <"$(sleep_dir)/failed/$b"
      _sf_hold="$(sleep_failed_hold "$b" 2>/dev/null)" || _sf_hold=""
      echo "deep sleep: last attempt FAILED at $(date -u -d "@$_sf_at" +%Y-%m-%dT%H:%MZ 2>/dev/null || echo '?') — $_sf_why; ${_sf_hold:+not tried again until $(date -u -d "@${_sf_hold#* }" +%Y-%m-%dT%H:%MZ 2>/dev/null || echo '?')}${_sf_hold:-tried again on the next pass}"
    fi
    case "$state" in
      current)
        echo "integrity: current — every engine file is what ${recorded:-this install} shipped" ;;
      modified)
        # Named separately from skew, and worded differently, because they ask
        # for different actions: skew says "ship the engine", MODIFIED says
        # "find out what someone did here, and why".
        echo "integrity: MODIFIED — diverged from ${recorded:-its recorded install}:"
        printf '%s\n' "$report" | sed -n 's/^path=/  /p'
        echo "  crew upgrade $b --force overwrites all of these — save what you need first" ;;
      unverified)
        echo "integrity: unverified — hired before content stamping; the next crew upgrade records one" ;;
    esac
    # The provenance half of #220, and this is the view it belongs in: the
    # table's NOTE has to fit one clause, while the operator who opened a
    # single box wants the marker line itself and which rig wrote it. Costs one
    # round trip on a one-box view, and none at all on the table.
    local rreport rconv rver rat
    rreport="$(rig_report "$b")"
    rconv="$(convergence_of "$rreport")"
    # `converged_*`, never `bootstrapped_*`: a box re-bootstrapped by a newer
    # rig carries both pairs and they differ, and what authorized the hire is
    # the convergence. Asking for the WHOLE key is what keeps the two apart —
    # rig writes `bootstrapped_at=` two lines above `converged_at=`, so a read
    # that went after the family (`.*_at=`, "grab the timestamp") would answer
    # with the first it met. Not the `^`: the key names do not overlap, so
    # anchored or not, `converged_at` never matches the bootstrap's line.
    rver="$(report_field rig:converged_by "$rreport")"
    rat="$(report_field rig:converged_at "$rreport")"
    case "$rconv" in
      converged)
        echo "rig: converged — $(report_field marker "$rreport")"
        # A converged box with no rig manifest was built by a rig older than
        # that file (rig#61) — old, not broken — so it says nothing rather than
        # inventing an alarm — the marker is what the verdict rests on.
        # rig records a BARE version (`converged_by=0.3.2-dev`), so the word
        # "rig" is crew's to supply — without it the line reads as a version of
        # nothing in particular.
        if [ -n "$rver" ]; then echo "     converged by rig $rver${rat:+ at $rat}"; fi ;;
      *)
        echo "rig: ${rconv^^} — $(convergence_detail "$rreport")"
        # roster_line prints "agent role from", so field 1 is the agent — and
        # an off-roster box yields nothing, which convergence_recovery renders
        # as a `<agent>` placeholder rather than a malformed command.
        echo "     $(convergence_recovery "$b" "$(roster_line "$b" | awk '{print $1}')")"
        echo "     crew hire $b refuses until this is fixed (--force overrides)" ;;
    esac
    # #221 — this line answered "can this box be reached?" with a test of
    # whether ONE FILE exists. ~/duty/duty.log is not written until the first
    # duty run, so `tail` exits 1 on every freshly hired box, `||` read that as
    # silence, and the detail view called a demonstrably reachable box
    # unreachable — the `integrity:` line three rows up is itself a `box exec`
    # round trip that answered. The window is every hire, for up to five
    # minutes, which is exactly when an operator runs this to check the hire
    # worked; in the reported instance it bought a round of diagnosis that
    # ended at "wait five minutes".
    #
    # Reachability comes from the probes already made, never from this read's
    # exit status — and from BOTH of them, not one. A box that answered neither
    # engine_report nor rig_report is the box nobody can talk to; a box that
    # answered one of them has a broken engine or an unreadable marker and is
    # very much reachable, so resting on a single silent probe would re-file
    # the same false alarm one layer down. No round trip is added: both
    # captures are already in hand, and this read is the same one it always
    # was.
    #
    # The hired/un-hired split keys on the report state, as does the `engine:`
    # line above: `absent` is a reachable box with no engine, while an empty
    # state means the box did not answer at all (#308).
    #
    # Stopped and unreachable keep printing "(unreachable)" and keep returning
    # 0, per the narrowness comment at the top of this branch: stopped is a
    # normal state, and #97's failure is reserved for a box that does not exist.
    # ONE exec for both of this view's box reads — #221's round-trip budget is
    # THREE and fleet-floor/test/cli.sh asserts the number, so the session
    # budget rides along with the duty-log tail rather than buying a fourth.
    #
    # A box that answers nothing yields no mark, and both halves come back
    # empty: `log` is then exactly what it was before this, so the unreachable
    # branch below still rests on the two probes already made and never on
    # this read's exit status.
    local probe rest budget health vitals log vkey vval
    # The read is INLINE and not a helper: fleet-floor/test/cli.sh pins this
    # `tail` inside cmd_status and requires the `|| true` beside it, because
    # the defect it guards is the duty-log read's exit status deciding
    # reachability. Extracting it would move the guard's subject out from
    # under it while leaving the property true and unasserted.
    #
    # The budget half asks the box for FINISHED ROWS rather than for numbers to
    # render here, and `load_conf` runs INSIDE that same exec because the
    # ceilings are a fact of the box's own conf/roles/*.conf: a lane is
    # configured there whether or not it has ever dispatched, and this host has
    # no way to resolve a role conf it does not have. Loading it here costs no
    # round trip — it is one more statement in the exec already being made, and
    # #221's count of three is unmoved.
    #
    # Silence on every failure path, deliberately. An engine older than the
    # budget has no session_budget_report, a box mid-install has no
    # instance.conf for load_conf to read, a box with no configured lane prints
    # nothing, and a box that answers nothing yields no mark at all — both
    # halves come back empty, so `log` is exactly what it was before this.
    # shellcheck disable=SC2016  # $HOME must expand INSIDE the box
    probe="$(bxn "$b" '
      [ -r "$HOME/duty/lib/common.sh" ] &&
        env DUTY_DIR="$HOME/duty" bash -c \
          ". \"$HOME/duty/lib/common.sh\"; load_conf; session_budget_report" 2>/dev/null
      echo "'"$STATUS_PROBE_MARK"'"
      [ -r "$HOME/duty/lib/common.sh" ] &&
        env DUTY_DIR="$HOME/duty" bash -c \
          ". \"$HOME/duty/lib/common.sh\"; tick_health_report \"$HOME/duty/duty.log\"" 2>/dev/null
      echo "'"$STATUS_HEALTH_MARK"'"
      grep -a "^VITALS " ~/duty/duty.log 2>/dev/null | tail -1
      echo "'"$STATUS_VITALS_MARK"'"
      tail -n 5 ~/duty/duty.log 2>/dev/null
    ' 2>/dev/null | tr -d '\r' || true)"
    # #483 rides here as a THIRD section of the same exec, between the budget
    # and the log tail. Whole-file grep and not `tail -n N | grep`: the newest
    # record is normally a few lines back, but a long session logs hundreds
    # inside one tick, and a window that loses the record on exactly the busy
    # box an operator is looking at is worse than a scan of a file tick.sh
    # already caps at 5 MB. fleet-floor/server/probe.sh selects it by the same
    # whole-file, binary-safe rule for the floor. Keeping both sites on that
    # rule is what makes "the two cannot disagree" a property of the code
    # rather than a claim about it.
    budget="${probe%%"$STATUS_PROBE_MARK"*}"
    rest="${probe#*"$STATUS_PROBE_MARK"}"
    [ "$probe" != "$budget" ] || budget=""   # no mark: nothing answered
    health="${rest%%"$STATUS_HEALTH_MARK"*}"
    rest="${rest#*"$STATUS_HEALTH_MARK"}"
    if [ "$rest" = "$health" ]; then rest="$health"; health=""; fi
    vitals="${rest%%"$STATUS_VITALS_MARK"*}"
    log="${rest#*"$STATUS_VITALS_MARK"}"
    # Same degradation as the budget half, one section along: a box that
    # answered nothing yields no marks, and `log` must come out as exactly
    # what it was before either section existed rather than swallowing the
    # whole capture into `vitals`.
    if [ "$rest" = "$vitals" ]; then vitals=""; log="$rest"; fi
    budget="${budget%$'\n'}"
    health="${health#$'\n'}"; health="${health%$'\n'}"
    vitals="${vitals#$'\n'}"; vitals="${vitals%$'\n'}"
    log="${log#$'\n'}"
    # #464 D7 — the balance the gate is already keeping, displayed. A budget
    # nobody can read without opening a dotfile is a budget nobody reads, and
    # this is the view an operator opens when a lane has gone quiet.
    #
    # The SECTION is omitted entirely when no lane is CONFIGURED, rather than
    # printed empty: the default is off, so on most boxes the honest report is
    # no report. A configured lane that has not dispatched yet still gets its
    # row, at zero — the operator who has just set a ceiling is exactly who
    # opens this view. Placed above the duty.log tail because it is the state,
    # and the tail is the narration.
    #
    # NOT telemetry (#327), which owns per-session accounting, outcomes and
    # vendor spend. This is one balance per lane and nothing else.
    # #483 — the box's own vitals, from the record the tick wrote. ABOVE the
    # budget because it is the more basic state: budget is what the work has
    # cost, vitals is whether the box can do any, and an operator opening this
    # view on a box that has gone quiet wants "it is out of disk" before "it
    # has spent 40% of its lane".
    #
    # The SECTION is omitted entirely on a box whose engine predates the probe
    # — the same rule the budget uses one line down, and for the same reason:
    # a heading over six em-dashes reads as a box that answered and had
    # nothing to say, which is the opposite of what happened.
    #
    # Rendered from vitals_rows and nothing else, so the words here and the
    # words on the floor are one string. See the contract on that function.
    if [ -n "$vitals" ]; then
      echo "vitals:"
      while IFS=$'\t' read -r vkey vval; do
        printf '  %s: %s\n' "$vkey" "$vval"
      done < <(vitals_rows "$vitals")
    fi
    if [ -n "$health" ]; then
      echo "tick health:"
      while IFS=$'\t' read -r vkey vval; do
        printf '  %s: %s\n' "$vkey" "$vval"
      done < <(tick_health_rows "$health")
    fi
    if [ -n "$budget" ]; then
      echo "budget:"
      printf '%s\n' "$budget"
    fi
    if [ -z "$state" ] && [ "$rconv" = unknown ]; then
      echo "  (unreachable)"
      # The store's reading for the box that did not answer (#758): labelled
      # `stored` on every line, read off the host, never off the box.
      stored_note "$b" | sed 's/^/  /'
    elif [ "$state" = absent ]; then
      # No engine, so a missing duty log is not the news — the absent engine
      # is. Factual and not prescriptive: `crew hire` is the action, but
      # whether it will be REFUSED belongs to the rig lines directly above,
      # which already carry the recovery for an unconverged box.
      echo "  not hired — no engine installed, so there is no duty log"
    elif [ -z "$log" ]; then
      # Absent and empty are the same fact here — nothing has run — and
      # telling them apart would mean deciding a meaning box-side, where no
      # offline test can reach it (rig_report's split, same rule).
      #
      # `no ticks yet` is NOT this line's own phrase: it is what the table
      # prints in NOTE for this same box a few hundred lines down (#224), and
      # the floor renders the same fact as `waiting` (#265). Three readers of
      # one state, so a third phrase here would mean an operator needs a
      # glossary to see that two views agree — which is the disagreement #265
      # was raised to end. Amended into #221's spec by triage on 2026-08-02.
      #
      # No hire stamp, deliberately. The only stamp in reach is $engine, which
      # is the engine VERSION (hired_at() reads ~/duty/VERSION line 1) and is
      # already on screen two rows up as `engine:` — so "hired at crew@0.1.0"
      # would be both redundant and read as a time it is not. The real
      # wall-clock stamp is that file's line 2, which `crew upgrade` rewrites
      # and engine_report does not carry.
      #
      # The wait is quoted from what `crew hire` told this operator minutes
      # ago (shared/install.sh's "first tick at the next 5-minute boundary"):
      # the answer to "did my hire work?" should read as the hire's own
      # promise, not as a new fact to interpret. It describes an ARMED box,
      # which every just-hired box is; a box disarmed after hire is a state
      # this view cannot see without a round trip it is not allowed to make
      # (#221's own budget), and the table — `crew status` with no argument —
      # is the reader that reports `disarmed` from counts it already has.
      echo "  no ticks yet — ~/duty/duty.log is written by the first tick, at the next 5-minute boundary"
    else
      printf '%s\n' "$log"
    fi
    return 0
  fi

  # 20, not 18: `crew-drill-reviewer` is 19 characters, so an 18-wide column
  # overflowed and shifted every field after it one place right on that row.
  #
  # INTEGRITY is its OWN column and not a decoration on ENGINE (#159): HOST vs
  # ENGINE is skew, INTEGRITY is whether the box is even running the engine it
  # names, and collapsing the two loses the only question `crew status` could
  # not answer before. 10 wide for `unverified`.
  local fmt='%-20s %-10s %-12s %-15s %-10s %-8s %-8s %s\n'
  local host; host="$(crew_version)"
  # shellcheck disable=SC2059
  printf "$fmt" MEMBER STATE HOST ENGINE INTEGRITY GH VENDOR NOTE
  local name agent role _from state hired ghs vs ghs_d vs_d note last
  local supp_age supp_kind supp_key supp_subject log_timestamped session_active lock_age
  local session_kind session_ceiling lock_ceiling lock_bound
  local report estate erecorded edisplay
  local rreport conv convnote stored_brief mem_held hold
  while read -r name agent role _from; do
    if ! box_exists "$name"; then
      # shellcheck disable=SC2059
      printf "$fmt" "$name" - "$host" - - - - "NOT CREATED — crew new $name"
      continue
    fi
    state="$(box_state "$name")"
    # The operator's hold first (#898): a member the operator stopped, paused
    # or unhired is said so, never read as the tick's own sleep. A frozen box
    # answers no exec, so nothing below is asked of it.
    hold="$(intent_note "$name")"
    if [ "$state" = frozen ] || { [ -n "$hold" ] && [ "$state" = stopped ]; }; then
      [ -n "$hold" ] || hold="frozen outside crew — crew pause $name records it, crew resume $name continues it"
      # shellcheck disable=SC2059
      printf "$fmt" "$name" "$(if [ "$state" = frozen ]; then echo paused; else intent_of "$name"; fi)" "$host" - - - - "$hold$(stored_brief="$(stored_note "$name" --brief)"; printf '%s' "${stored_brief:+ · $stored_brief}")"
      continue
    fi
    if [ "$state" = "stopped" ]; then
      # A member staged at hire or upgrade is ASLEEP: the host tick put it to
      # sleep and wakes it when its board has work (#885, as #875 on the floor).
      local stopped_note="stopped — crew up starts it, and crew hire $name puts it on duty"
      [ ! -f "$CONFIG_DIR/store/staged/$name.bench" ] || stopped_note="asleep — the host tick wakes it when its board has work"
      local st_state=stopped _sl_since _sl_why _sl_idle
      # Deep asleep (#993 B2): its disk back to its checkpoint, its memory in
      # the store, and woken like any sleeper.
      if sleep_is_asleep "$name"; then
        read -r _sl_since _sl_why _sl_idle <<<"$(sleep_line "$name")"
        st_state=deep-sleep
        stopped_note="deep asleep since $(date -u -d "@$_sl_since" +%Y-%m-%d 2>/dev/null || echo '?') ($_sl_why, idle $(sleep_human "${_sl_idle:-0}") then) — its disk back to $RESET_LABEL, its memory in the store; the host tick wakes it when its board has work"
      fi
      # shellcheck disable=SC2059
      printf "$fmt" "$name" "$st_state" "$host" - - - - "$stopped_note$(stored_brief="$(stored_note "$name" --brief)"; printf '%s' "${stored_brief:+ · $stored_brief}")$(tn="$(task_note "$name")"; printf '%s' "${tn:+ · $tn}")"
      continue
    fi
    report="$(engine_report "$name")"
    # A box that answered nothing gets the store's reading beside whatever
    # the row concludes (#758): the last pull, labelled as such.
    stored_brief=""
    [ -n "$report" ] || stored_brief="$(stored_note "$name" --brief)"
    hired="$(report_field stamp "$report")"
    estate="$(report_field state "$report")"
    erecorded="$(report_field recorded "$report")"
    # One exec, no network, same evidence the floor reads — see auth_from_flow.
    read -r ghs vs tickage armed cpaused supp_age supp_kind supp_key \
      log_timestamped session_active lock_age session_kind session_ceiling \
      <<<"$(auth_from_flow "$name")"
    ghs="${ghs:-unknown}"; vs="${vs:-unknown}"; tickage="${tickage:--1}"
    # An older engine, or a box that answered nothing, reports no counts. Treat
    # that as "armed" rather than inventing an alarm: absence of evidence about
    # cron is not evidence that cron is gone, and the old behaviour (say
    # nothing) is the safe one to fall back to.
    armed="${armed:-1}"; cpaused="${cpaused:-0}"
    supp_age="${supp_age:--1}"; supp_kind="${supp_kind:--}"; supp_key="${supp_key:--}"
    log_timestamped="${log_timestamped:-0}"; session_active="${session_active:-0}"; lock_age="${lock_age:--1}"
    # An engine older than #624 answers eleven fields, so these two are empty
    # on exactly the boxes whose `SESSION START` lines the second clause below
    # could not have used anyway. Defaulting them to "nothing declared" is what
    # makes an un-upgraded box's reading bit-identical to today's.
    session_kind="${session_kind:--}"; session_ceiling="${session_ceiling:--1}"
    # The CLI's half of floor.units.stuck_verdict, and the same two clauses in
    # the same order (#624 D3). Computed here rather than inside the ladder
    # below because the ladder's rungs are single conditions.
    #
    #   · a session is in flight and declared a ceiling  → that ceiling + the
    #     kill grace. The knob is deliberately NOT consulted: it bounds a run
    #     with no session to speak for it, and capping a declared ceiling with
    #     it would re-introduce the false alarm this replaces, silently, on the
    #     boxes whose operator had raised it.
    #   · nothing in flight, or a START carrying no `timeout=`  → STUCK_AFTER_S
    #     unchanged, which is the one meaning of CREW_FLOOR_STUCK_AFTER that
    #     this keeps intact.
    #
    # `session_active` gates the first clause because the floor's `cur` is None
    # for an orphan past the six-hour bound, and a ceiling read off a dead
    # session's line is exactly the second source of truth this refuses.
    # auth_from_flow clears both fields at that bound too, so this gate is
    # belt-and-braces rather than the only thing holding the two apart.
    #
    # `10#` — THE WIRE CARRIES DIGITS, AND THIS READER TURNS THEM INTO A
    # NUMBER, which is where the floor does it too: `int(m.group(4))` in
    # units.derive_sessions. Neither reader normalises the LOG, because the
    # record is the box's and D1 is that it is read rather than restated.
    # Bash reads a leading zero in an arithmetic context as octal, and a role
    # conf may legitimately say `TIMEOUT_BUILD=0900` — nothing between it and
    # `session.sh`'s `timeout=${tmo}s` canonicalises, and GNU `timeout 0900`
    # runs the session happily. Without `10#` that reaches `$(( ))` as an
    # invalid octal literal: the guards above do NOT stop it, because the
    # regex matches and `test -gt` parses base 10. The expansion is then a
    # FATAL error under `set -euo pipefail`, so `cmd_status` returns 1 out of
    # this `while read` and the roster stops printing at that box while the
    # floor renders it fine — the disagreement this whole change removes,
    # wearing its worst hat. It is also what `lock_ceiling` is RENDERED from
    # three screens down, so the canonical value has to be the stored one.
    #
    # THE VALIDATION IS ONE REGEX AND NOT A `test`, because `test` is the other
    # fixed-width reader in this clause and it fails the same way `$(( ))` does.
    # `^0*([1-9][0-9]*)$` does all three jobs at no width at all: digits only,
    # POSITIVE (at least one non-zero digit, so `0` and `0000` fall through to
    # the fallback exactly as `-gt 0` made them), and it captures the ceiling
    # with leading zeros stripped — as a STRING, which is the only form of it
    # bash can hold for a wire value of arbitrary length. `[ "$session_ceiling"
    # -gt 0 ]` stood here until this was found and must not come back: on
    # twenty-four digits it exits 2 with `integer expression expected` on the
    # operator's stderr, mid-roster, and the clause is then SKIPPED — so a live
    # session with an enormous declared ceiling was graded against
    # STUCK_AFTER_S and a 700s lock read STUCK here while the floor, whose
    # `int()` has no range, read it healthy. #624's own defect, inside #624's
    # own fix.
    #
    # Past SESSION_CEILING_MAX_S the ceiling is SATURATED rather than computed
    # with. `$(( ))` would wrap silently and fabricate a number that is nobody's
    # record; saturating grades identically to the floor's unbounded arithmetic
    # for every lock age that can exist, which is the agreement being defended
    # rather than the arithmetic. The gate is taken on the capture's LENGTH
    # against the constant's own length, so the two cannot drift apart. The
    # saturated value is never rendered: `lock_ceiling` is read in exactly one
    # place, the STUCK note, and reaching it needs a lock age past 10^18.
    lock_ceiling=-1
    lock_bound="$STUCK_AFTER_S"
    if [ "$session_active" = 1 ] && [[ "$session_ceiling" =~ ^0*([1-9][0-9]*)$ ]]; then
      if [ "${#BASH_REMATCH[1]}" -gt "${#SESSION_CEILING_MAX_S}" ]; then
        lock_ceiling=$SESSION_CEILING_MAX_S
      else
        lock_ceiling=$(( 10#$session_ceiling ))
      fi
      lock_bound=$(( lock_ceiling + SESSION_KILL_GRACE_S ))
    fi
    # `nofail` aged into a verdict HERE, on the host, with the same rule the
    # floor applies. SILENT_AFTER_S must equal floor.py's; shared/test asserts
    # it, because two readers with private thresholds is the defect this whole
    # helper exists to remove.
    # The never-ticked branch is floor.py's `never_ticked = tick_age < 0`, and
    # shared/test asserts the two boundaries match for the same reason it
    # asserts SILENT_AFTER_S does: a verdict that exists in one reader only is
    # exactly the disagreement auth_from_flow was written to remove. It comes
    # FIRST because "no age at all" is not a point on the freshness scale —
    # falling through to the else called a box hired a minute ago `stale` (#265).
    for _v in ghs vs; do
      if [ "${!_v}" = nofail ]; then
        if [[ "$tickage" =~ ^-?[0-9]+$ ]] && [ "$tickage" -lt 0 ]; then
          printf -v "$_v" waiting
        elif [[ "$tickage" =~ ^[0-9]+$ ]] && [ "$tickage" -lt "$SILENT_AFTER_S" ]; then
          printf -v "$_v" flowing
        else
          printf -v "$_v" stale
        fi
      fi
    done
    # The wire vocabulary is lowercase and shared with the floor; the TABLE
    # shouts. A dead login is the one row an operator must not skim past, and
    # it earned its capitals long before this column changed source.
    ghs_d="$ghs"; vs_d="$vs"
    [ "$ghs" = missing ] && ghs_d=MISSING
    [ "$vs"  = missing ] && vs_d=MISSING
    note=""; conv=""; convnote=""
    # Convergence is asked ONLY of an un-hired box, and that is a budget
    # decision as much as a semantic one: a hired box already proved it could
    # run, so a healthy steady-state fleet pays no extra round trip at all and
    # this column costs exactly what it cost before (the same rule engine_report
    # is written to). The window where it matters is bring-up, and in that
    # window every OTHER signal is derived through an engine that does not
    # exist yet — GH and VENDOR both read `unknown`, which is why nothing in
    # this table carried the failure (#220).
    if [ -z "$hired" ]; then
      hired="not hired"
      rreport="$(rig_report "$name")"
      conv="$(convergence_of "$rreport")"
      case "$conv" in
        converged) note="crew hire $name" ;;
        incomplete)
          convnote="INCOMPLETE — $(convergence_detail "$rreport"); $(convergence_recovery "$name" "$agent")" ;;
        unknown)
          convnote="convergence unknown — $(convergence_detail "$rreport"); crew hire refuses until it can read the marker" ;;
      esac
    fi
    if [ "$ghs" = missing ] || [ "$vs" = missing ]; then
      note="⚠ log in: crew login $name gh|agent${note:+; $note}"
      # A failing vendor probe has two very different causes, and they were
      # indistinguishable: the box is genuinely logged out, OR the ROSTER named
      # the wrong agent and we just probed with the wrong vendor profile. The
      # second reads as the first forever, because nothing compared the
      # roster's claim against what the box was actually installed as.
      #
      # Only asked when the probe already failed: on a healthy fleet this costs
      # nothing, and this is exactly the moment an operator is staring at
      # MISSING wondering why. (A mismatch where BOTH vendor CLIs happen to be
      # installed stays invisible here; the floor reports it unconditionally,
      # since probe.sh is one round trip either way.)
      if [ "$vs" = MISSING ]; then
        actual="$(box_agent "$name")"
        if [ -n "$actual" ] && [ "$actual" != "$agent" ]; then
          note="⚠ $ROSTER says '$agent', box installed as '$actual' — probing the WRONG vendor"
        fi
      fi
      # A box both logged out AND disarmed says both (#773). The disarmed note
      # was the `elif` below, so it never showed on a logged-out box, while the
      # floor reported the box disarmed from the same counts: the two consoles
      # disagreed about one box, and every creds-free drill pass carried three
      # false `agree` FAILs for it.
      if [ -n "$hired" ] && [ "$hired" != "not hired" ] && [ "$armed" = 0 ]; then
        if [ "$cpaused" != 0 ]; then
          note="$note; paused by operator — resume from the console"
        else
          note="$note; disarmed — no cron line; crew hire $name arms it"
        fi
      fi
    elif [ -n "$hired" ] && [ "$hired" != "not hired" ] && [ "$armed" = 0 ]; then
      # Not armed: cron will never fire here, so the newest duty.log line is a
      # fact about the past and reads as though the box is working. The floor
      # says the same thing from the same counts (#189) — that agreement is the
      # point, and drill/rehearsal-app.sh asserts it on a real host.
      if [ "$cpaused" != 0 ]; then
        note="paused by operator — resume from the console"
      else
        note="disarmed — no cron line; crew hire $name arms it"
      fi
    elif [ -n "$hired" ] && [ "$hired" != "not hired" ] \
         && [ "$log_timestamped" = 1 ] && { ! [[ "$tickage" =~ ^[0-9]+$ ]] \
           || [ "$tickage" -ge "$SILENT_AFTER_S" ]; }; then
      state=offline
      if [[ "$tickage" =~ ^[0-9]+$ ]]; then
        note="SILENT — no tick for $(status_duration "$tickage")"
      else
        note="tick age unknown — waiting for a valid probe"
      fi
    elif [ -n "$hired" ] && [ "$hired" != "not hired" ] \
         && [[ "$lock_age" =~ ^[0-9]+$ ]] \
         && [ "$lock_age" -gt "$lock_bound" ]; then
      state=working
      if [ "$lock_ceiling" != -1 ]; then
        # Name the bound, not only the age: an operator who can see 62m and not
        # the 60m it passed cannot tell a wedge from a raised threshold. Word
        # for word the floor's sentence, because the two consoles describing
        # one box differently is the defect, not the wording.
        note="STUCK — duty run has held the lock for $(status_duration "$lock_age"), past the $session_kind session's $(status_duration "$lock_ceiling") ceiling"
      elif [ "$session_active" = 1 ]; then
        # In flight, ceiling unknown. Today's sentence to the byte: there is no
        # bound to name that the box has told us about, and inventing one from
        # the host's idea of this lane is the second source of truth refused
        # above.
        note="STUCK — duty run has held the lock for $(status_duration "$lock_age")"
      else
        note="STUCK — duty run has held the lock for $(status_duration "$lock_age") with no session in flight, past $(status_duration "$STUCK_AFTER_S")"
      fi
    elif [ -n "$hired" ] && [ "$hired" != "not hired" ] \
         && [ "$session_active" = 1 ]; then
      state=working
      note="session active"
    elif [ -n "$hired" ] && [ "$hired" != "not hired" ] \
         && [[ "$supp_age" =~ ^[0-9]+$ ]]; then
      state=suppressed
      supp_subject="${supp_key%@*}"
      note="for $(status_duration "$supp_age") — $supp_kind resume breaker at $supp_subject"
    elif [ -n "$hired" ] && [ "$hired" != "not hired" ]; then
      # `|| true` is load-bearing, exactly as it is in box_state, box_agent and
      # box_registry: ~/duty/duty.log does not exist until the first duty run
      # writes it, so `tail` exits 1, bxn propagates that, `pipefail` takes it,
      # and the assignment died under `set -e` — killing the table at the first
      # never-ticked box with no message at all (#224). That is not an edge
      # case during bring-up: it is EVERY box, for the first five minutes.
      #
      # It also makes `no ticks yet` reachable. The fallback was written for
      # exactly this box and could never render, because the assignment that
      # would leave `last` empty ended the command first.
      #
      # An UNREACHABLE box never arrives here: it answers no engine_report, so
      # `hired` is empty and the branch above claims the row. That separation
      # is the point — a box nobody can talk to must not read as a healthy box
      # that has simply not ticked (#221, one call site over).
      last="$(bxn "$name" 'tail -n 1 ~/duty/duty.log 2>/dev/null' 2>/dev/null | tr -d '\r' | cut -c1-60 || true)"
      note="${last:-no ticks yet}"
    fi
    # Convergence WINS the note outright, over the login advice above. Both are
    # true of an unconverged box, and only one of them is worth doing: logging
    # in a box that has no vendor CLI installed fixes nothing, and `crew hire`
    # will refuse it either way. The note must carry the action that actually
    # moves the box forward, which is the bootstrap.
    # An `if`, not `[ … ] && …`: this file already carries that scar twice
    # (cmd_upgrade's loop, hire_box's force_arg) — the short form takes the
    # test's exit status, and here the common case is the empty one.
    if [ -n "$convnote" ]; then note="$convnote"; fi
    if [ -n "$stored_brief" ]; then note="${note:+$note · }$stored_brief"; fi
    # The wire vocabulary is lowercase; MODIFIED shouts for the same reason
    # MISSING does — it is the one row an operator must not skim past, and the
    # note names the version it diverged from so the column stays one word.
    case "$estate" in
      modified)
        edisplay=MODIFIED
        note="⚠ engine MODIFIED since ${erecorded:-its install} — crew status $name lists the files${note:+; $note}" ;;
      absent) edisplay=- ;;
      *)      edisplay="${estate:--}" ;;
    esac
    # A running box the store still holds the memory of (a failed write-back,
    # #763 round 8) says so on its own row: its pulls land only the log.
    mem_held="$(memory_held_of "$name")"
    # Once: an unreachable box's stored note already carries it.
    case "$note" in *"memory HELD since"*) ;; *)
      [ -z "$mem_held" ] || note="memory HELD since $mem_held — re-run: crew reset $name${note:+; $note}" ;;
    esac
    [ -z "$hold" ] || note="$hold${note:+; $note}"
    # The operator's task orders (#1013): the hold, parked claims, one under way.
    local tnote; tnote="$(task_note "$name")"
    [ -z "$tnote" ] || note="${note:+$note · }$tnote"
    # shellcheck disable=SC2059
    printf "$fmt" "$name" "$state" "$host" "$hired" "$edisplay" "$ghs_d" "$vs_d" "$note"
  done < <(read_roster)
  # Each member's re-stage with its fleet's repository (#1014, #1028 r8 C),
  # whatever its intent: owed with its failures in a row, or failed and why.
  local rs_name rs_note rs_any=0
  while read -r rs_name _; do
    [ -n "$rs_name" ] || continue
    rs_note="$(restage_note "$rs_name")"
    [ -n "$rs_note" ] || continue
    [ "$rs_any" -eq 1 ] || { echo; echo "re-stage (#1014):"; rs_any=1; }
    echo "  $rs_name: $rs_note"
    [ "$(restage_unreadable_ticks "$rs_name")" -lt "$RESTAGE_UNREADABLE_AFTER" ] ||
      echo "  $rs_name: its duty lock could not be read for $(restage_unreadable_ticks "$rs_name") ticks — not re-staged while a run may be going"
  done < <(read_roster 2>/dev/null)
  push_sched_report
  # The disk (#993): the pool against its marks, the gap no instance accounts
  # for, and each member's disk, snapshots and last trim. A read: nothing
  # is written.
  echo
  disk_report "$(disk_survey_json)" 1 2>/dev/null || echo "disk — the survey could not be read"
  fleet_rules_report
}

# push_sched_report — the host's push scheduler, as it last said (#1024 PR
# 3a: the floor's front writes pushes/.sched/status when it changes, and at
# least every minute): its slots, waits and guarantees, and a line for each
# fleet whose guaranteed fast slots are short of its FLEET_PUSH_FAST_MIN.
# Nothing when no floor ever ran one; said stale past three minutes.
push_sched_report() {
  local f="$HOST_STATE_DIR/pushes/.sched/status" at age
  [ -f "$f" ] || return 0
  at="$(stat -c %Y "$f" 2>/dev/null)" || return 0
  age=$(( $(date +%s) - at ))
  echo
  if [ "$age" -gt 180 ]; then
    echo "pushes: the host's push scheduler last spoke $((age / 60))m ago: is the floor running?"
    return 0
  fi
  LC_ALL=C tr -cd '\n -~' <"$f" | head -n 20
}

# The last command is the status source returns, under set -e (#1058).
:
