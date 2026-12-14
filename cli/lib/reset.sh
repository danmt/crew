# cli/lib/reset.sh — crew reset and its armed checkpoint: cut, restore, the
# settle and the memory carry.
# Sourced by cli/crew; no module runs on its own (#1058).
# shellcheck shell=bash


# --- crew reset: the `armed` checkpoint (#589) -------------------------------
#
# THE CHECKPOINT'S VERSION IS RECORDED HOST-SIDE, NOT INFERRED FROM THE IMAGE.
# `armed` is one fixed label by the ruling, so unlike `crew gold` — which
# spells the version into `gold-crew-<ver>` — this family has nowhere in the
# label to put it, and reading it back out of a snapshot would mean starting
# the box the reset exists to roll back. So `--cut` WRITES what it cut, beside
# the fleet definition the floor already writes per-box files into.
#
# D5 is the sharp edge and this is where it is blunted: the stale mark is set
# BEFORE the engine that invalidates the checkpoint is installed, by every verb
# that installs one, so the refusal fires on a fact somebody recorded rather
# than on a comparison reconstructed weeks later by whatever the box happens to
# answer. The live comparison in restore_box is a backstop for an engine
# installed by no crew verb at all, not the primary — and it cannot be the
# primary, because it is read from inside a box that a fleet-wide reset may
# well find stopped.
checkpoint_dir() { printf '%s\n' "$CONFIG_DIR/checkpoints"; }
checkpoint_file() { printf '%s\n' "$(checkpoint_dir)/$1.conf"; }
# Parsed, never sourced: three strings are not worth executing a file for, and
# this one is written by a verb that runs as the operator (same call the
# box_agent reader makes about instance.conf).
#
# A READ THAT FAILS ANSWERS EMPTY, AND SAYS SO IN ITS CONTRACT — rc is always
# 0. This used to end on a bare `sed … | head -1 | tr …`, which under `set -euo
# pipefail` returns a FAILURE for an unreadable record (sed exits 2 on EACCES;
# mode 000, or a re-pointed CREW_CONFIG_DIR owned by another uid). Whether that
# aborts the command or is inert depends entirely on the CALLER — bash
# suppresses errexit for the whole dynamic extent of a function invoked in a
# condition or an `&&`/`||` list, and all three call sites happen to be exactly
# that. So nothing misbehaves today, and that is not a property anybody can
# maintain: `local x; x="$(checkpoint_field …)"` as a plain statement is one
# refactor away and would abort a fleet verb between two boxes. The failure is
# absorbed here, once, where the question is asked.
#
# Empty is the fail-safe answer and not a shrug: restore_box refuses on it, in
# the same direction as its neighbours — an unreadable listing is not "no
# label", an unreadable lock is not "idle", an unreadable version is not "the
# versions agree". Captured and then printed rather than streamed, so a read
# that fails PART WAY through cannot emit a truncated version string that
# compares as a real one.
#
# AND `head` IS GONE RATHER THAN ABSORBED, which the fixtures caught and the
# first draft of this fix did not. `head -1` closes the pipe on the first
# match, so on a record carrying the key twice — a readable file, nothing
# wrong with it — sed takes SIGPIPE, pipefail promotes 141, and collapsing
# THAT to empty would refuse a box whose checkpoint is perfectly good. sed
# stops itself with `q` instead: one process, no pipe to break, and "the first
# value wins" stays true because it is the only one read.
checkpoint_field() { # KEY BOX — rc 0 always; empty when it cannot be answered
  local f v
  f="$(checkpoint_file "$2")"
  [ -f "$f" ] || return 0
  v="$(sed -n "/^$1=/{s/^$1=//p;q;}" "$f" 2>/dev/null | tr -d '"'\''\r')" || v=
  printf '%s\n' "$v"
}
checkpoint_record() { # BOX VERSION — the cut's own write; clears any stale mark
  local f; f="$(checkpoint_file "$1")"
  mkdir -p "$(checkpoint_dir)" || return 1
  # Written whole to a temporary and moved into place: a reset reading this
  # file half-written would see no version and refuse a box that has a good
  # checkpoint, and `mv` within one directory is atomic.
  #
  # Cleaning up after itself on both arms, and swallowing the shell's own
  # diagnostic, exactly as checkpoint_mark_stale does — the two halves of one
  # store answering a failed write differently is how the next reader learns
  # the wrong lesson. Nothing READS the litter (only `<box>.conf` is ever
  # read), so this is symmetry rather than correctness; the raw `bash: … :
  # Permission denied` printed above crew's own named FAILED line is the half
  # that is worth it on its own.
  {
    printf '# crew reset checkpoint record for %s (#589 D5). Written by crew.\n' "$1"
    printf 'CHECKPOINT_VERSION=%s\n' "$2"
    printf 'CHECKPOINT_CUT_AT=%s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
    printf 'CHECKPOINT_STALE=\n'
    # The fleet repository epoch its staging took (#1014): "<fleet>:<epoch>",
    # or empty when it has taken none.
    printf 'CHECKPOINT_REPO_EPOCH=%s\n' "$(restage_epoch_of "$1")"
  } 2>/dev/null >"$f.tmp.$$" || { rm -f "$f.tmp.$$" 2>/dev/null; return 1; }
  mv -f "$f.tmp.$$" "$f" || { rm -f "$f.tmp.$$" 2>/dev/null; return 1; }
}
# checkpoint_mark_stale BOX VERSION — "this box's engine moved to VERSION after
# its checkpoint was cut". Called by cmd_upgrade in the same write as the
# upgrade. rc 0 marked (or nothing to mark) · 1 the mark could not be written.
#
# A box with NO record gets none, and that is rc 0: there is no checkpoint to
# invalidate, and inventing a record here would make `reset` refuse with a
# version pair it made up instead of refusing for the true reason, which is
# D4's missing label. The other two arms are REAL failures and say so — a
# record that could not be read or could not be rewritten leaves the box with
# an `armed` checkpoint that outranks the engine and no mark saying so, and
# D5 makes that fact load-bearing. Reporting it as marked is the one thing
# worse than failing to mark it.
checkpoint_mark_stale() { # BOX VERSION
  local f; f="$(checkpoint_file "$1")"
  [ -f "$f" ] || return 0
  local body
  body="$(grep -v '^CHECKPOINT_STALE=' "$f" 2>/dev/null)" || return 1
  { printf '%s\n' "$body"; printf 'CHECKPOINT_STALE=%s\n' "$2"; } 2>/dev/null >"$f.tmp.$$" \
    || { rm -f "$f.tmp.$$" 2>/dev/null; return 1; }
  mv -f "$f.tmp.$$" "$f" || { rm -f "$f.tmp.$$" 2>/dev/null; return 1; }
}

# checkpoint_stale_gate BOX VERSION — mark BOX's `armed` checkpoint stale, and
# say whether the engine change that follows may proceed. rc 0 proceed · 1 do
# NOT install. Called by EVERY verb that installs an engine, BEFORE it stages
# anything.
#
# THE MARK IS A PRECONDITION TO MOVING THE ENGINE, NOT A NOTE AFTERWARDS, and
# both halves of that sentence were defects until this round.
#
# "Every verb": `cmd_upgrade` was the only caller, and it is not the only route
# an engine moves by. `hire_box` installs whenever the installed version does
# not match, unconditionally on a `-dev` tree, and on --force; `cmd_up` calls
# `hire_box` for every roster box. So a routine `crew up` moved the engine past
# the checkpoint and marked nothing, leaving only restore_box's live comparison
# — which is read through `box exec` and therefore answers nothing at all on a
# stopped box, and a fleet with boxes down is precisely what `crew reset --all`
# is for. A same-version `-dev` re-bake marks too: the version string cannot
# detect that move, and the image still holds the older tree.
#
# "Before": marking after the install meant a write that failed left the box
# running a NEW engine and its checkpoint claiming the OLD one is current, with
# nothing durable saying otherwise — the exact silent downgrade D5 exists to
# stop, and a warning printed once into an upgrade log is not a durable
# anything. Marking first inverts the failure: a mark that cannot be written
# refuses the install, so the box and its checkpoint both stay exactly as they
# were and nothing drifts.
#
# The residual failure is chosen rather than emergent. If the mark lands and
# the install then fails, the checkpoint reads stale for a move that did not
# happen: `crew reset` refuses that box until it is re-cut. That is a FALSE
# REFUSAL, and it is the direction to fail in — the other direction is a silent
# engine downgrade with nothing red anywhere. The caller's failure arm says so
# rather than leaving it to be discovered at the next reset.
#
# A box with NO record is rc 0 with nothing written: there is no checkpoint to
# invalidate, and inventing a record here would make `reset` refuse with a
# version pair crew made up instead of refusing for the true reason, which is
# D4's missing label.
checkpoint_stale_gate() { # BOX VERSION
  local f; f="$(checkpoint_file "$1")"
  [ -f "$f" ] || return 0
  local cut_at; cut_at="$(checkpoint_field CHECKPOINT_VERSION "$1")"
  # The engine is NOT moving (#797): the checkpoint was cut at the very release
  # being installed, so it still restores the engine the box will run. The
  # release version is identity (install.sh's stamp, hire's own skip), so the
  # same version is the same engine — except a development tree, whose bytes
  # can change under one version string; hire re-bakes those, and they are
  # marked here as before. Nothing is written: a mark already standing stays.
  if [ -n "$cut_at" ] && [ "$cut_at" = "$2" ] && [[ "$2" != *-dev* ]] && is_engine_version "$2"; then
    return 0
  fi
  if checkpoint_mark_stale "$1" "$2"; then
    echo "  note: $1's $RESET_LABEL checkpoint is now STALE (cut at crew@${cut_at:-unknown}, engine moving to crew@$2); re-cut with: crew reset --cut $1"
    return 0
  fi
  echo "  REFUSED — $1's $RESET_LABEL checkpoint could NOT be marked stale at $f, and an engine is not installed over a checkpoint that would still claim to match it. Nothing was staged and nothing was installed; make that path writable, or remove the record, and run this again."
  return 1
}

# box_snapshot_labels NAME — the labels `box info` lists, one per line. rc 1
# when the listing cannot be read at all, which is NOT the same answer as "no
# labels" and must never collapse into it: D4 exists because a reset path that
# assumes the snapshot is there fails on exactly the sick boxes it is for.
#
# The TEXT view, not `--json`. `box info <box>` is documented as the way to
# read the labels ("'box info <box>' lists the labels", box:630) and its
# SNAPSHOTS block is one indented label per line; `box info --json` is a raw
# `incus list --format json` passthrough whose snapshot entries carry the
# daemon's own naming, which is a shape crew would be guessing at. box_state
# uses --json because `status` is a documented top-level key there; this is a
# different question with a different documented answer.
box_snapshot_labels() { # NAME
  local info
  info="$(box info "$1" 2>/dev/null)" || return 1
  case "$info" in *SNAPSHOTS*) ;; *) return 1 ;; esac
  # Stops at the blank line that closes the block, so the "Clone one: box new
  # --name <new> --from <box>/<label>" footer beneath it can never be read as
  # a label.
  printf '%s\n' "$info" | awk '
    $1 == "SNAPSHOTS" && $2 == "(none)" { exit }
    $1 == "SNAPSHOTS" && NF == 1 { block = 1; next }
    block && NF == 0 { exit }
    block { print $1 }
  '
}
# has_reset_checkpoint NAME — rc 0 present · 1 absent · 2 the listing could not
# be read. Three-valued for _reaper_entry_state's reason: an unreadable listing
# scoring the same as a missing label would restore, or refuse, on evidence
# nobody gathered.
has_reset_checkpoint() { # NAME
  local labels
  labels="$(box_snapshot_labels "$1")" || return 2
  grep -qx -- "$RESET_LABEL" <<<"$labels"
}

# box_used_pct NAME — the box's ROOT filesystem, percent used, as a bare
# integer. Root and not /tmp: cycle_box reads /tmp because a restart's whole
# subject is the tmpfs it clears, while a checkpoint freezes the root disk,
# and #589's own 91% measurement is a root-filesystem reading.
box_used_pct() { # NAME
  local pct
  pct="$(bxn "$1" 'df -Pk / 2>/dev/null | tail -1 | tr -s " " | cut -d" " -f5' \
    2>/dev/null | tr -d '%\r' | tail -1 || true)"
  case "$pct" in ''|*[!0-9]*) return 1 ;; *) printf '%s\n' "$pct" ;; esac
}
# box_large_paths NAME — what is large on this box, biggest first. This is the
# half of D7's refusal that does the work: a percentage sends the operator to
# go look, while "13G /swapfile-drill, 13G /swapfile" tells them the answer is
# box#178 and not a crew problem at all. Read as root over `/`, one depth, so
# the swapfiles and /var are visible — they are the whole finding on the fleet
# as measured, and every one of them is outside anything the reaper can reach.
# Read as ROOT, and root is the HOST's (#795): the box tenant has no sudo (box
# #177), so the in-box `sudo -n du` this used alone answered nothing on every
# real box and every disk-ceiling refusal read `largest: unavailable` — the
# percentage-only refusal #652 exists to forbid. The host reaches root through
# its Incus socket, the same `box incus … exec` the snapshot delete above
# uses; the in-box sudo stays as the fallback for a host whose box CLI cannot.
box_large_paths() { # NAME
  local out
  out="$(box incus "$1" -- exec "{}" -- sh -c 'du -shx /* 2>/dev/null | sort -rh | head -4 | tr "\n" ";"' \
    </dev/null 2>/dev/null | tr -d '\r' | tail -1)" || out="" # Decision-path empty fallback: a failed exec answers empty, which sends this read to the in-box sudo below
  if [ -n "$out" ]; then printf '%s\n' "$out"; return 0; fi
  bxn "$1" 'sudo -n du -shx /* 2>/dev/null | sort -rh | head -4 | tr "\n" ";"' \
    2>/dev/null | tr -d '\r' | tail -1 || true
}

# reset_drain_gate NAME FORCE_SECONDS MODE — #588's contract, consumed rather
# than re-implemented (D6). MODE is `cut` or `restore`. Prints the human reason
# on a skip. rc 0 proceed · 1 skip. The `unreadable` arm counts as busy for the
# reason cmd_restart gives it: a lock state nothing could read is not evidence
# the box is free.
#
# --force-after FORCES THE RESTORE PATH AND NOT THE CUT, and that is a decision
# rather than an accident. D6 says the flag is the same flag; D7 step 1 says
# the cut's on-demand sweep takes this same duty lock with `flock -n`. Both
# cannot hold, so one of them has to give, and forcing is the wrong one to
# keep for two reasons: a sweep run under a live session is #457 D1's named
# hazard (a reaper deleting files beneath a session), and a cut that skipped
# reclaiming would freeze an unreclaimed box as the floor the fleet returns to
# forever, which is the entire subject of D7. Announcing "proceeding" and then
# failing at the reaper — which is what the emergent behaviour did — is worse
# than either. So a held lock skips the cut whatever its age, at exit 3, which
# is what `crew help reset` says the contract is. The flag keeps #588's
# validation, spellings and default to the letter on both paths.
reset_drain_gate() { # NAME FORCE_SECONDS MODE
  local name="$1" force_seconds="$2" mode="$3" state age
  read -r state age <<<"$(drain_probe "$name")"
  [ "$state" != idle ] || return 0
  if [ "$state" = busy ] && [[ "$age" =~ ^[0-9]+$ ]] && [ "$age" -ge "$force_seconds" ]; then
    if [ "$mode" = cut ]; then
      echo "  $name: SKIPPED busy — duty lock held for $(status_duration "$age"); --force-after does not apply to --cut (the on-demand reaper D7 requires takes this same lock, and a checkpoint of a box that could not be reclaimed becomes the floor every later reset returns to)"
      return 1
    fi
    echo "  $name: duty lock held for $(status_duration "$age") — force-after reached; proceeding"
    return 0
  fi
  if [[ "$age" =~ ^[0-9]+$ ]]; then
    echo "  $name: SKIPPED busy — duty lock held for $(status_duration "$age")"
  elif [ "$state" = busy ]; then
    echo "  $name: SKIPPED busy — duty lock age unavailable"
  else
    echo "  $name: SKIPPED busy — duty lock state unreadable"
  fi
  return 1
}

# cut_box NAME — D1, D7 and D5's write, for one box. rc 0 cut · 1 refused.
cut_box() { # NAME
  local name="$1" pct large stamp ver agent profile rc replaced=0
  # D1's preconditions. A checkpoint of a box that is not logged in, or not
  # hired, is worse than none: the restore that uses it comes back looking
  # like it worked and the box cannot do a minute's work.
  if ! bxn "$name" 'gh auth status >/dev/null 2>&1' 2>/dev/null; then
    echo "  $name: REFUSED — not logged in to GitHub (an $RESET_LABEL checkpoint of a box without credentials restores to a box that cannot work); log it in with: crew login $name gh (or $(box_shell_hint "$name"))"
    return 1
  fi
  stamp="$(hired_at "$name")"
  if [ -z "$stamp" ]; then
    echo "  $name: REFUSED — not hired (no engine to checkpoint); hire it with: crew hire $name"
    return 1
  fi
  # LOGGED IN IS BOTH HALVES, and the lifecycle prose in `crew help` says so:
  # the human login step is `gh auth login` AND the agent profile's own login.
  # A box with live GitHub credentials and a logged-out vendor CLI is the
  # half-built box D1 refuses — every session it starts dies at the model, and
  # the checkpoint would freeze that state as the one the fleet returns to.
  #
  # AFTER the hired check, deliberately: the agent is read from the
  # `instance.conf` the install writes, so an unhired box has no answer here
  # and must be told it is unhired rather than told its agent is unreadable.
  # From instance.conf and not the roster line, so a named off-roster box is
  # covered too, and so the probe is run against the agent the box was ACTUALLY
  # installed as rather than the one the roster believes it should be.
  agent="$(box_agent "$name")"
  if [ -z "$agent" ]; then
    echo "  $name: REFUSED — hired, but it does not say which agent it was installed as (no BOT_AGENT in its instance.conf), so its vendor login cannot be proved; re-hire it with: crew hire $name"
    return 1
  fi
  profile="$(agent_conf "$agent")"
  if [ ! -f "$profile" ]; then
    echo "  $name: REFUSED — installed as agent '$agent', which resolves to no profile at $profile, so its vendor login cannot be proved; 'crew profiles' lists the ones this fleet has"
    return 1
  fi
  if ! vendor_probe "$name" "$agent"; then
    echo "  $name: REFUSED — its $agent CLI is not logged in (an $RESET_LABEL checkpoint of a box that cannot reach its model restores to a box that cannot work); log it in with: crew login $name agent (or $(box_shell_hint "$name"))"
    return 1
  fi
  # AN UNPARSEABLE STAMP IS NOT A VERSION TO RECORD. This coerced to the
  # literal `unknown` and wrote it, which put a nonempty non-version into
  # CHECKPOINT_VERSION by the cut's own hand — and restore_box's emptiness
  # check sailed straight past it, reconstructing `restored to armed
  # (crew@unknown)` from a record that looked present. Legacy SHA-only stamps
  # are a real and supported state, so this is reachable and not theoretical.
  if ! ver="$(stamp_version "$stamp" 2>/dev/null)"; then
    echo "  $name: REFUSED — its engine stamp '$stamp' is not a version that can be recorded (a legacy SHA-only stamp, or malformed), and a checkpoint whose version cannot be compared cannot be safely restored; re-hire it with: crew hire $name"
    return 1
  fi
  # D7, in its ruled order: reclaim, THEN measure, THEN decide. Measuring
  # first would refuse boxes the reaper was about to fix, which is the one
  # thing step 2 names. The sweep's own output is forwarded — it is the
  # operator's evidence for the figure the next line prints.
  echo "  $name: reclaiming before measuring (reaper, on demand)"
  rc=0
  # shellcheck disable=SC2016  # $HOME must expand INSIDE the box, not here
  bxn "$name" '"$HOME"/duty/bin/reap-now.sh' 2>/dev/null || rc=$?
  if [ "$rc" -ne 0 ]; then
    # reap-now.sh documents three, and asserting the first for all of them was
    # wrong in the one case that is not an edge: 127 is every box still on a
    # pre-#589 engine, which is the WHOLE FLEET on the first `--cut` anybody
    # runs. Telling that operator a duty tick holds a lock sends them to look
    # at the wrong thing entirely.
    case "$rc" in
      199) echo "  $name: REFUSED — the on-demand reaper did not complete (a duty tick took the duty lock between the drain probe and now); nothing cut" ;;
      127) echo "  $name: REFUSED — the on-demand reaper did not complete (this box has no reap-now.sh — its engine predates it); upgrade it first with: crew upgrade $name" ;;
      *)   echo "  $name: REFUSED — the on-demand reaper did not complete (it exited $rc); nothing cut" ;;
    esac
    return 1
  fi
  if ! pct="$(box_used_pct "$name")"; then
    echo "  $name: REFUSED — could not read the root filesystem; a checkpoint is not cut on an unmeasured box"
    return 1
  fi
  if [ "$pct" -gt "$RESET_MAX_USED_PCT" ]; then
    large="$(box_large_paths "$name")"
    # THE COMPOSITION, NOT ONLY THE PERCENTAGE (D7 step 3). Whatever is inside
    # the image becomes the floor the fleet returns to forever, so the operator
    # is told what to clear rather than told to go look.
    echo "  $name: REFUSED — root filesystem ${pct}% used after reclaiming, over the ${RESET_MAX_USED_PCT}% ceiling"
    if [ -n "$large" ]; then
      echo "      largest: ${large%;}"
    else
      echo "      largest: unavailable (neither the host's box incus exec nor passwordless sudo in the box could read / as root)"
    fi
    echo "      whatever is in an $RESET_LABEL image is the floor every later reset returns to; clear it before cutting"
    return 1
  fi
  # The disk guard (#993): no snapshot past the pool's critical mark — and
  # asked BEFORE the old checkpoint is removed, so a refusal leaves it whole.
  disk_snapshot_gate "$name" || return 1
  # A re-cut REPLACES: D5 names `--cut` as the repair after every upgrade, so
  # it has to work unattended, and `incus snapshot create` refuses a label that
  # already exists. box has no delete-a-snapshot row, and its own doctrine
  # sends anything that is not a box invariant to `box incus` — the `{}`
  # placeholder puts the resolved instance where this call needs it rather
  # than appended at the end.
  # Three-valued here for the same reason the restore path is: an unreadable
  # listing is not "there is no label to replace". Read as the latter, the cut
  # below would fail on an `armed` that is still perfectly good and report it
  # as a box left with no checkpoint at all — a false alarm about the one
  # state D4 refuses on.
  case "$(has_reset_checkpoint "$name"; echo $?)" in
    2)
      echo "  $name: REFUSED — could not read its snapshot labels, so a re-cut cannot tell whether $RESET_LABEL is there to replace; nothing cut and nothing removed"
      return 1 ;;
    0)
      if ! box incus "$name" -- snapshot delete "{}" "$RESET_LABEL" </dev/null >/dev/null 2>&1; then
        echo "  $name: REFUSED — could not replace the existing $RESET_LABEL checkpoint; it is unchanged"
        return 1
      fi
      replaced=1 ;;
  esac
  # THE CHECKPOINT CARRIES `.memory-pending` (#763 review). A box restored
  # from it boots with the marker, and duty.sh holds every tick under its own
  # lock until the host writes the memory back (reset_restore_memory removes
  # the marker in the same locked step) — so the box's `*/5` cron can never
  # win the lock first and run a session with no ledgers, and the write-back
  # never lands over what such a session wrote. Touched into the LIVE box for
  # exactly the snapshot's duration, and removed on every path out of it.
  # The trim every snapshot is owed (#993): blocks the guest freed and never
  # discarded would be pinned by the checkpoint for as long as it lives. Here,
  # past every refusal, so a cut that refuses runs nothing in the box.
  disk_trim_before_snapshot "$name"
  bxn "$name" 'mkdir -p ~/duty && touch ~/duty/.memory-pending' >/dev/null 2>&1 \
    || echo "  $name: NOTE — .memory-pending could not be written; a box restored from this checkpoint ticks before its memory is back (shared/docs/host-maintenance.md)"
  if ! box snapshot "$name" "$RESET_LABEL" </dev/null >/dev/null; then
    bxn "$name" 'rm -f ~/duty/.memory-pending' >/dev/null 2>&1 || true
    # Said loudly, and said ACCURATELY. When the delete above landed, this box
    # is left with no checkpoint at all — exactly the state D4 refuses on weeks
    # later with nobody knowing why — and when it did not, the old one is still
    # there. Reporting the first case in the second one would send an operator
    # to repair a box that does not need it, and the reverse is worse.
    if [ "$replaced" -eq 1 ]; then
      echo "  $name: FAILED — the $RESET_LABEL snapshot was not taken and the previous one was already removed; this box now has NO checkpoint. Repair with: crew reset --cut $name"
    else
      echo "  $name: FAILED — the $RESET_LABEL snapshot was not taken; the box's checkpoint state is unchanged"
    fi
    return 1
  fi
  bxn "$name" 'rm -f ~/duty/.memory-pending' >/dev/null 2>&1 \
    || echo "  $name: NOTE — .memory-pending is still set on the live box; remove it with: $(box_shell_hint "$name"), then rm -f duty/.memory-pending"
  if ! checkpoint_record "$name" "$ver"; then
    echo "  $name: FAILED — $RESET_LABEL was cut but its version could not be recorded at $(checkpoint_file "$name"); re-cut once the path is writable"
    return 1
  fi
  echo "  $name: $RESET_LABEL cut at crew@$ver; root filesystem ${pct}% used"
}

# restore_box NAME — D4, D5 and D3, for one box. rc 0 restored · 1 refused.
#
# Stop, confirm stopped, restore, start — cycle_box's discipline, for its
# reason: a stop that does not take must never be followed by anything, and
# here "anything" includes rolling a running box's disk out from under it.
# reset_checkpoint_refusal NAME — why NAME's `armed` checkpoint cannot be
# restored, as the sentence after "REFUSED — ", or nothing when it can (the
# checks a stopped box allows: the label, and the version recorded beside it).
# restore_box's own, and deep sleep's (#993), which restores the same label.
reset_checkpoint_refusal() { # NAME
  local name="$1" recorded stale
  case "$(has_reset_checkpoint "$name"; echo $?)" in
    2)
      echo "could not read its snapshot labels; a reset is not performed on an unverified box"
      return 0 ;;
    1)
      # Never a fallback to `bootstrapped` or `pristine` (D-out): both return a
      # creds-free, unhired box, which is a bootstrap and not a maintenance.
      echo "no $RESET_LABEL checkpoint (crew reset --cut $name takes one); it is NOT rolled back to any other label"
      return 0 ;;
  esac
  recorded="$(checkpoint_field CHECKPOINT_VERSION "$name")"
  stale="$(checkpoint_field CHECKPOINT_STALE "$name")"
  # AN UNKNOWN VERSION IS NOT "NO MISMATCH". The label is guest-side and the
  # record is host-side, so they drift by more routes than one: `--cut`'s own
  # `checkpoint_record` failing after `box snapshot` landed (which leaves the
  # snapshot on the box and says so), a re-pointed CREW_CONFIG_DIR, a host
  # config restored from a backup predating the cut. In every one of them the
  # checkpoint's version cannot be proved current, and D5's hazard is an
  # unattended --all caller downgrading an engine with nothing red anywhere.
  # So this refuses, in the same direction as the two reads either side of it:
  # an unreadable listing is not "no label", an unreadable lock is not "idle",
  # and an unreadable version is not "the versions agree". One arm covers
  # missing, unreadable and malformed alike — checkpoint_field answers empty
  # for all three, and none of them is evidence of anything.
  if [ -z "$recorded" ]; then
    echo "its $RESET_LABEL checkpoint records no engine version at $(checkpoint_file "$name") (missing, unreadable or malformed), so restoring it could silently downgrade the engine. Repair with: crew reset --cut $name"
    return 0
  fi
  # NONEMPTY IS NOT THE SAME QUESTION AS COMPARABLE. `unknown` is the case that
  # matters, because a `--cut` used to write it itself out of an unparseable
  # stamp — but any non-version string lands here, and none of them can be
  # compared with what the box runs. On a stopped box the live side is empty by
  # construction, so this arm is the only one left to notice.
  if ! is_engine_version "$recorded"; then
    echo "its $RESET_LABEL checkpoint records '$recorded' at $(checkpoint_file "$name"), which is not an engine version and cannot be compared with the box's, so restoring it could silently downgrade the engine. Repair with: crew reset --cut $name"
    return 0
  fi
  if [ -n "$stale" ]; then
    echo "its $RESET_LABEL checkpoint was cut at crew@$recorded and the box was upgraded to crew@$stale since; restoring it would silently downgrade the engine. Repair with: crew reset --cut $name"
    return 0
  fi
  return 0
}

restore_box() { # NAME
  local name="$1" recorded refusal live state why pstate hold_rc stopped_here=0 creds="" creds_read=0
  refusal="$(reset_checkpoint_refusal "$name")"
  if [ -n "$refusal" ]; then
    echo "  $name: REFUSED — $refusal"
    return 1
  fi
  recorded="$(checkpoint_field CHECKPOINT_VERSION "$name")"
  # A BACKSTOP, AND ONLY A BACKSTOP — the comment here used to claim more than
  # it could deliver, which is how the defect stayed hidden. It is read through
  # `box exec`, so it answers NOTHING on a stopped box, and the restore path
  # accepts stopped boxes; a fleet with boxes down is exactly what `--all` is
  # for. So a live read must never be what D5 rests on, and since this round it
  # is not: every verb that installs an engine marks the checkpoint stale
  # first, host-side, where a stopped box cannot switch the answer off. What is
  # left for this arm is an engine installed by no crew verb at all — a hand
  # `install.sh`, a restored host config predating the move — and for that it
  # is worth keeping. A live version that cannot be read is still not evidence
  # of a mismatch. The recorded side is guaranteed a version above.
  live="$(stamp_version "$(hired_at "$name")" 2>/dev/null || echo)"
  if [ -n "$live" ] && [ "$recorded" != "$live" ]; then
    echo "  $name: REFUSED — its $RESET_LABEL checkpoint was cut at crew@$recorded and the box now runs crew@$live; restoring it would silently downgrade the engine. Repair with: crew reset --cut $name"
    return 1
  fi
  state="$(box_state "$name")"
  if [ "$state" != stopped ]; then
    # Its memory goes to the store before the disk goes back to the checkpoint
    # (#761): the ledgers, the breaker, duty.log — everything a restore wipes
    # — are what the box gets back below, and what the floor shows meanwhile.
    local drain_out
    if ! drain_out="$(cmd_drain "$name" 2>&1)"; then
      echo "  $name: REFUSED — drain failed ($(printf '%s' "$drain_out" | tail -1)); a box whose evidence the store does not hold is not reset"
      return 1
    fi
    # ITS LIVE CREDENTIALS CROSS THE RESET (#765). The checkpoint holds the
    # logins of the day it was cut; one set or rotated since (crew login, the
    # floor) would go back to that copy — revoked, or past its refresh date.
    # Read off the live disk into this shell's memory, never the host's disk,
    # and written back once the restored box answers.
    # The export always answers one line (credentials_line): `CREDS1 - -` is
    # nothing to carry; any other `CREDS1` is the payload; `CREDS-FAIL`, or no
    # line at all, is a failure to read — said, never read as "none" and
    # never carried in part (rounds 13, 14).
    creds="$(credentials_line "$name")"
    case "$creds" in
      "CREDS1 - -") creds=""; creds_read=1 ;;
      "CREDS1 "*) creds_read=1 ;;
      *) echo "  $name: NOTE — its live credentials could not be read ($( [ -n "$creds" ] && printf '%s' "${creds#CREDS-FAIL }" || printf 'the box gave no answer' )); the checkpoint's come back with the restore"
         creds="" ;;
    esac
    if ! box down "$name" </dev/null; then
      echo "  $name: FAILED — stop command failed; nothing restored"
      return 1
    fi
    state="$(box_state "$name")"
    if [ "$state" != stopped ]; then
      echo "  $name: FAILED — stop did not take (state: $state); NOT restoring"
      return 1
    fi
    stopped_here=1
  fi
  # The store HOLDS the member's memory from here until it is written back
  # (#763 round 6): the box's own `.memory-pending` expires after its grace,
  # and a full pull of the restored disk past that — a retried reset's drain,
  # the tick's stop, a floor poll — would prune the store to the checkpoint's
  # week-old copy, which the retry would then write back as "restored".
  [ "$stopped_here" -eq 1 ] \
    || echo "  $name: NOTE — it was stopped, so its live credentials could not be read; the checkpoint's come back with the restore"
  # No store at all (3) holds nothing and is said where the export fails.
  hold_rc=0
  store_py memory-hold --box "$name" >/dev/null 2>&1 || hold_rc=$?
  if [ "$hold_rc" -ne 0 ] && [ "$hold_rc" -ne 3 ]; then
    # Nothing was restored, so a box this reset stopped goes back up as it
    # was, and either way its state is said (#763 round 7).
    if [ "$stopped_here" -eq 1 ] && box start "$name" </dev/null; then
      echo "  $name: REFUSED — the store could not hold its memory across the restore; nothing restored, the box started again as it was"
    else
      echo "  $name: REFUSED — the store could not hold its memory across the restore; nothing restored, and the box is STOPPED (start it with: box start $name)"
    fi
    return 1
  fi
  # The restored disk carries whatever staging its checkpoint was cut with
  # (#1014): one cut before its fleet's repository last changed owes a
  # re-stage, made strictly once the box answers (member_restage_gate below).
  restage_owed_after_restore "$name"
  # --force because there is no terminal here to confirm on: `box restore` is
  # a confirm row and refuses outright without one.
  if ! box restore "$name" "$RESET_LABEL" --force </dev/null; then
    echo "  $name: FAILED — restore failed; the box is stopped and NOT started$([ -z "$(fleet_repo_epoch)" ] || echo " (its disk is as it was, and owes no re-stage for it)")"
    # The disk did not go back: its files are still the truth.
    store_py memory-release --box "$name" >/dev/null 2>&1 || true
    restage_putback "$name"
    return 1
  fi
  # What a failure from here on leaves behind (round 10): the credentials read
  # before the restore exist only in this shell, and the box has the
  # checkpoint's — a re-run would carry THOSE as if they were live.
  local creds_lost=""
  [ -z "$creds" ] || creds_lost=" — and its live credentials, read before the restore, did not go back: it holds the checkpoint's (set them again with crew login $name gh|agent once it answers)"
  # Not asked of the disk guard (#993), deliberately: a restore only shrinks
  # a disk, so a reset helps a full pool recover.
  if ! box start "$name" </dev/null; then
    echo "  $name: FAILED — restored to $RESET_LABEL but the start failed; start it with: box start $name${creds_lost} — and the store HOLDS its memory until a reset writes it back (its pulls land only the log meanwhile): re-run crew reset $name"
    return 1
  fi
  if ! wait_box_free_kb "$name" >/dev/null; then
    echo "  $name: FAILED — restored and started, but its guest stayed unreachable after $RESTART_READY_ATTEMPTS probes; inspect with: $(box_shell_hint "$name")${creds_lost} — and the store HOLDS its memory until a reset writes it back (its pulls land only the log meanwhile): re-run crew reset $name"
    return 1
  fi
  # The restored disk holds the checkpoint's task-orders.txt and a live
  # crontab (#1013): the host's orders go in FIRST, through the one crontab
  # resume, which keeps it paused while an order or a failed staging holds
  # the member — a stale copy would resume a parked claim, or claim under a
  # no-new-claims hold. One that owes a re-stage (#1014) is left to the gate
  # below: it pauses the crontab, re-stages, and arms through the same resume
  # only once that is done — a veto is never resumed. Its crontab is paused
  # now if it has orders (#1013 r4): a step that fails before the gate (its
  # memory) must not leave the checkpoint's stale copy live.
  if ! restage_owed "$name"; then
    task_cron_arm "$name" || true
  elif task_has_orders "$name" || [ -e "$(task_dir)/$name.unstaged" ]; then
    bxn "$name" "$(host_pause_sh)" >/dev/null 2>&1 || true
  fi
  if [ "$creds_read" -eq 1 ] && [ -n "$creds" ]; then
    local carried
    if carried="$(bxpipe "$name" "$(host_credentials_import_sh)" "$creds" 2>/dev/null | tr -d '\r' | tail -1)" \
       && [ "${carried#carried }" != "$carried" ]; then
      echo "  $name: its live credentials carried across the restore (${carried#carried } file(s))"
    else
      echo "  $name: NOTE — its live credentials did not come back across the restore; it runs on the checkpoint's (set them again: crew login $name gh|agent)"
    fi
  fi
  creds=""
  # The checkpoint's disk may predate a rotation, and a carry that did not
  # come back leaves it on the checkpoint's values: the pool's current value
  # is written again whatever the carry did (#774).
  pool_fanout "$name" all "reset" || true
  if ! reset_restore_memory "$name"; then
    echo "  $name: FAILED — restored to $RESET_LABEL and started, but its memory did not come back from the store (above); its ticks run without it once the box's own grace passes (MEMORY_PENDING_GRACE_S) — and the store HOLDS its memory until a reset writes it back (its pulls land only the log meanwhile): re-run crew reset $name"
    return 1
  fi
  # A deep sleeper reset is a sleeper woken: its memory is back (#993).
  ! sleep_is_asleep "$name" || { sleep_clear "$name"; echo "  $name: it was deep asleep — awake now"; }
  # The restored disk carries the staging it was cut with: a member that owes
  # a re-stage (#1014) gets it now, or is held, before its duty runs on.
  if ! member_restage_gate "$name"; then
    if restage_owed_failed "$name"; then
      echo "  $name: restored to $RESET_LABEL (crew@$recorded), but held — it could not be re-staged with its fleet's repository (above)"
    else
      echo "  $name: restored to $RESET_LABEL (crew@$recorded), but not started — its re-stage failed this time (above); its next start tries again"
    fi
    return 1
  fi
  # THE PAUSE AND THE CAP ARE KEPT (#763 review). The restored disk's cron is
  # live, and the box had to be up for its memory to be written — but a
  # paused box is the host's to keep down, and a box past FLEET_MAX_RUNNING
  # is the host tick's to start when there is work. Both go back down here,
  # the paused one with its crontab paused again first; a duty that already
  # holds the lock is never cut short — the host tick stops it once idle.
  why="$(reset_settle_why "$name")"
  if [ -z "$why" ]; then
    echo "  $name: restored to $RESET_LABEL (crew@$recorded) and started"
    return 0
  fi
  # The crontab of a paused box is paused FIRST, whatever the lock says
  # (#763 round 3): the restored disk's cron is live, and a duty holding the
  # lock right now is no reason to let the next `*/5` start another session
  # on a box the operator paused. Only the stop waits for idle.
  [ "$why" != paused ] || bxn "$name" "$(host_pause_sh)" >/dev/null 2>&1 || true
  read -r pstate _ <<<"$(drain_probe "$name")"
  if [ "$pstate" != idle ]; then
    case "$why" in
      paused) echo "  $name: restored to $RESET_LABEL (crew@$recorded) and started; the operator holds it — its crontab is paused again, but a duty already holds its lock ($pstate), so the host tick stops it once idle" ;;
      *) echo "  $name: restored to $RESET_LABEL (crew@$recorded) and started; it is ${why%%:*}, but a duty already holds its lock ($pstate) — the host tick stops it once idle" ;;
    esac
    return 0
  fi
  if ! box_down_settled "$name"; then
    case "$why" in
      # A paused box is the host's to keep down and the host tick never
      # touches it: a stop that did not take is the operator's to repeat.
      paused)
        echo "  $name: restored to $RESET_LABEL (crew@$recorded) and started, but the stop the operator's hold asks for FAILED twice — its crontab is paused; stop it with: box down $name"
        return 1 ;;
      # Past the cap the restore LANDED: the box is on its checkpoint with its
      # memory back, and the host tick's idle rule stops a box that buys
      # nothing (#786: a stop sent while the guest was still settling timed
      # out, and a landed restore read as a failed reset).
      *)
        echo "  $name: restored to $RESET_LABEL (crew@$recorded) and started; it is ${why%%:*} (${why#held:} of $FLEET_MAX_RUNNING boxes running), but its stop did not take after a retry — left running for the host tick, which stops it once idle"
        return 0 ;;
    esac
  fi
  case "$why" in
    paused) echo "  $name: restored to $RESET_LABEL (crew@$recorded), its memory written back, and stopped again — the operator holds it" ;;
    *) echo "  $name: restored to $RESET_LABEL (crew@$recorded), its memory written back, and stopped again — ${why#held:} of $FLEET_MAX_RUNNING boxes running; the host tick starts it when there is work" ;;
  esac
}

# box_down_settled NAME — a graceful stop, given the guest's boot a chance to
# finish first (#786). A stop sent to a guest still starting its units can be
# ignored until systemd is up, and `box down` then gives up on its own
# deadline. So: wait (bounded) for systemd to call the boot done, stop, and on
# a refusal wait once more and retry. rc 0 when the box went down. reset's
# settle found it; restart and down stop a just-started box too (the rc12
# round: `crew down` right after a restart hung on its deadline, #839). On a
# booted guest the wait answers at once.
RESET_SETTLE_BOOT_S="${CREW_RESET_SETTLE_BOOT_S:-90}"
RESET_STOP_RETRY_S="${CREW_RESET_STOP_RETRY_S:-15}"
box_down_settled() {
  local name="$1"
  # `--wait` blocks until the boot transaction ends, whatever it ends in;
  # its answer is not graded here — `degraded` is a booted guest too.
  bxn "$name" "timeout $RESET_SETTLE_BOOT_S systemctl is-system-running --wait >/dev/null 2>&1; true" >/dev/null 2>&1 || true
  box down "$name" </dev/null && return 0
  echo "  $name: the stop did not take; retrying once in ${RESET_STOP_RETRY_S}s"
  sleep "$RESET_STOP_RETRY_S"
  box down "$name" </dev/null
}

# reset_settle_why NAME — why a freshly restored box goes back down: `paused`
# (the host's marker stands), `held:<n>` (n other unpaused roster boxes run,
# the cap is full), or nothing (it stays up).
reset_settle_why() {
  local name="$1" other running=0
  # A restore ends a frozen member's session, so its pause is a stop now.
  [ "$(intent_of "$name")" != paused ] || intent_set "$name" stopped
  if intent_held "$name"; then echo paused; return 0; fi
  while read -r other _; do
    if [ -z "$other" ] || [ "$other" = "$name" ]; then continue; fi
    ! intent_held "$other" || continue
    [ "$(box_state "$other")" != running ] || running=$((running + 1))
  done <<<"$(read_roster)"
  [ "$running" -lt "${FLEET_MAX_RUNNING:-2}" ] || echo "held:$running"
  return 0
}

# reset_restore_memory NAME — the member's memory back onto the restored
# disk (#761): every state file and ledger the store holds for the box,
# written under ~/duty before its first tick, so the box makes no refusal it
# had already made and the weekly reset costs the fleet nothing it knows.
# box_memory_of NAME — the BOX_MEMORY the box's role conf declares, for the
# status line that sets it beside the observed peak.
box_memory_of() {
  local _agent role _rest
  read -r _agent role _rest <<<"$(roster_line "$1")"
  [ -n "$role" ] || { printf 'unknown'; return 0; }
  # The LAST role of a two-role line: create_box sources them in order and the
  # last one's figures are the box's (#763 round 4).
  sed -n 's/^BOX_MEMORY="\{0,1\}\([^"]*\)"\{0,1\}$/\1/p' "$CREW_ROOT/shared/conf/roles/${role##*,}.conf" 2>/dev/null | head -1 | grep . || printf 'unknown'
}

# reset_restore_memory NAME [sleep] — write NAME's memory back from the
# store. With `sleep` (a deep sleeper's wake, #993 r1) the archive is unpacked
# only while the box's `.memory-pending` still stands: a box whose own duty
# already ran past that marker's grace has newer state than the store's, and
# a write-back over it would destroy that work. rc 0 written back (or there
# was nothing to write) · 1 failed · 2 not written: the box ran since.
reset_restore_memory() {
  local name="$1" mode="${2:-}" dir f base count=0 out
  dir="$(mktemp -d)"
  # A store that cannot be read is a FAILURE, not "no memory": the box has
  # ledgers in there and would run without them. A store that holds nothing
  # for the box (first reset, never drained) is the honest nothing, and the
  # box's `.memory-pending` is lifted so its ticks run.
  if ! out="$(store_py export --box "$name" --dir "$dir" 2>&1)"; then
    echo "  $name: memory restore FAILED — the store could not be read ($(printf '%s' "$out" | tail -1)); the box ticks without its ledgers once its grace passes"
    rm -rf "$dir"; return 1
  fi
  for f in "$dir"/.* "$dir"/*; do
    [ -f "$f" ] || continue
    base="${f##*/}"
    # A continuation names a transcript the agent keeps outside ~/duty, and
    # the restore just put that store back a week: a stub written back would
    # resume a session that is no longer there — one failed session per key
    # for an agent that does not check first (#763 round 5). The handoff note
    # is the memory that crosses a reset; the next session starts fresh.
    # `.trim-owed` is the box's word to the host about ITS disk (#993); the
    # restored disk is not the one it spoke of.
    case "$base" in duty.log|.duty.lock*|.identity|.idle-ticks|.session-continue.*|.session-resume.*|.trim-owed) rm -f "$f"; continue ;; esac
    count=$((count + 1))
  done
  if [ "$count" -eq 0 ]; then
    echo "  $name: the store holds no memory file to restore (first reset, or never drained)"
    rm -rf "$dir"
    bxn "$name" 'rm -f ~/duty/.memory-pending' >/dev/null 2>&1 \
      || echo "  $name: NOTE — .memory-pending could not be lifted; the box ticks once its grace passes"
    store_py memory-release --box "$name" >/dev/null 2>&1 || true
    return 0
  fi
  # One archive, shipped through bxput (the stdin-shipping exec site the
  # floor's suite knows), unpacked UNDER THE DUTY LOCK: a tick that lands
  # while the memory is being written finds the lock held and skips, so the
  # first duty that runs reads the whole memory and never half of it. A
  # failure is said, by name: a box without its ledgers is not quietly fine.
  tar -C "$dir" -cf "$dir.tar" . || { echo "  $name: memory restore FAILED — the archive could not be built"; rm -rf "$dir" "$dir.tar"; return 1; }
  if ! bxput "$name" "$dir.tar" "duty/.memory-restore.tar" 2>/dev/null; then
    echo "  $name: memory restore FAILED — the archive did not reach the box; its first tick runs without its ledgers"
    rm -rf "$dir" "$dir.tar"; return 1
  fi
  if [ "$mode" = sleep ]; then
    # shellcheck disable=SC2016  # expands inside the box
    out="$(bxn "$name" 'cd ~/duty && flock .duty.lock -c "if [ -e .memory-pending ]; then tar -xf .memory-restore.tar && rm -f .memory-restore.tar .memory-pending && echo restored; else rm -f .memory-restore.tar; echo ran-since; fi"' 2>&1 | tr -d '\r' | tail -1)"
  else
    out="$(bxn "$name" 'cd ~/duty && flock .duty.lock -c "tar -xf .memory-restore.tar && rm -f .memory-restore.tar .memory-pending" && echo restored' 2>&1 | tr -d '\r' | tail -1)"
  fi
  rm -rf "$dir" "$dir.tar"
  if [ "$out" = ran-since ]; then
    echo "  $name: memory NOT written back — its own duty ran before the write-back (its .memory-pending was gone), so its state is newer than the store's"
    return 2
  fi
  if [ "$out" != restored ]; then
    echo "  $name: memory restore FAILED — the archive did not unpack under the duty lock (${out:-no answer}); its first tick runs without its ledgers"
    return 1
  fi
  # Written back: the box's files are the truth again, and its pulls land.
  store_py memory-release --box "$name" >/dev/null 2>&1 \
    || echo "  $name: NOTE — the store's hold on its memory could not be lifted; its full pulls land only the log until it is (store.py memory-release --box $name)"
  echo "  $name: memory restored from the store under the duty lock — $count file(s)"
}

cmd_reset() {
  local all=0 cut=0 force_hours="$RESTART_FORCE_AFTER_HOURS" force_seconds
  local -a named=() reset_targets=()
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --all) all=1; shift ;;
      --cut) cut=1; shift ;;
      --force-after) need_value "$@"; force_hours="$2"; shift 2 ;;
      --*) usage_error "unknown argument '$1' (usage: $(synopsis_of reset))" ;;
      *) named+=("$1"); shift ;;
    esac
  done
  # #588's own validation, to the letter: the flag means the same thing here,
  # so it must refuse the same spellings. A threshold that wrapped through
  # Bash arithmetic would become permission to roll back a live session's box.
  case "$force_hours" in ''|*[!0-9]*) usage_error "--force-after requires a positive whole number of hours" ;; esac
  while [ "${force_hours#0}" != "$force_hours" ]; do force_hours="${force_hours#0}"; done
  [ -n "$force_hours" ] || usage_error "--force-after requires a positive whole number of hours"
  # shellcheck disable=SC2071  # equal-width decimal strings compare lexically
  if [ "${#force_hours}" -gt 16 ] \
     || { [ "${#force_hours}" -eq 16 ] && [[ "$force_hours" > 2562047788015215 ]]; }; then
    usage_error "--force-after is too large (maximum: 2562047788015215 hours)"
  fi
  force_seconds=$((10#$force_hours * 3600))
  # The threshold is an env override, so it is validated like one and not
  # trusted. `CREW_RESET_CUT_MAX_USED_PCT=80%` would otherwise reach `[ -gt ]`
  # as a non-integer, and under `set -e` that ends the whole command in the
  # middle of a fleet-wide cut — some boxes checkpointed, some not, and no
  # summary. The reaper's own _reaper_whole exists for this exact failure.
  #
  # ON THE CUT PATH ONLY, because that is the only path that reads it. Before
  # the loop still, so a `--cut` fails fast without touching a box — but an
  # operator with a malformed value exported in their shell was having every
  # `crew reset` die on a variable the restore never consults, and the
  # variable's own name says which path it belongs to.
  if [ "$cut" -eq 1 ]; then
    case "$RESET_MAX_USED_PCT" in
      ''|*[!0-9]*) die "CREW_RESET_CUT_MAX_USED_PCT must be a whole percentage, not '$RESET_MAX_USED_PCT'" ;;
    esac
    [ "$RESET_MAX_USED_PCT" -le 100 ] \
      || die "CREW_RESET_CUT_MAX_USED_PCT must be 100 or less, not '$RESET_MAX_USED_PCT'"
  fi
  if [ "$all" -eq 1 ] && [ "${#named[@]}" -ne 0 ]; then usage_error "usage: $(synopsis_of reset)"; fi
  if [ "$all" -eq 0 ] && [ "${#named[@]}" -eq 0 ]; then usage_error "usage: $(synopsis_of reset)"; fi
  need_box
  [ -f "$ROSTER" ] || die "no roster at $ROSTER"
  require_operator_config "crew reset"
  # --all is the ROSTER, not every box on the host — `crew upgrade --all`'s
  # rule, for its stated reason (#37): a disarmed box carrying a real identity
  # must not be rolled back by routine maintenance.
  if [ "$all" -eq 1 ]; then mapfile -t reset_targets < <(roster_names); RESET_ALL=1; else reset_targets=("${named[@]}"); RESET_ALL=0; fi
  host_job reset reset_run "$cut" "$force_seconds" "$force_hours" \
    ${reset_targets[@]+"${reset_targets[@]}"}
}

reset_run() { # CUT FORCE_SECONDS FORCE_HOURS TARGET...
  local cut="$1" force_seconds="$2" force_hours="$3"; shift 3
  local -a reset_targets=("$@")
  local name
  local done_n=0 skipped=0 failed=0 skipped_names="" failed_names="" held_names="" owed_names=""
  # THE REFUSAL/FAILURE SPLIT IS #589's AND IS NOT REOPENED HERE. A box the
  # version interlock refuses counts into `failed` and is listed under
  # `failed:`, which that issue's fixtures pin deliberately. D4 asks that a
  # refused weekly reset "read as one in the log, not as a failure to be tuned
  # away", and it does: the per-box line says REFUSED and names `crew reset
  # --cut <box>` as the repair, verbatim, in the job log — and the boundary
  # line this run ends on says "a box FAILED or was REFUSED" rather than
  # asserting a failure the log may not contain. Recounting the summary would
  # move a contract this issue inherits rather than owns.
  if [ "${#reset_targets[@]}" -eq 0 ]; then
    echo "reset: no box selected — nothing to do"
    return "$EXIT_NOTHING_TO_DO"
  fi
  if [ -t 0 ]; then
    printf 'reset plan (%s, %sh force-after):' "$([ "$cut" -eq 1 ] && echo "cut $RESET_LABEL" || echo "restore to $RESET_LABEL")" "$force_hours"
    printf ' %s' "${reset_targets[@]}"
    printf '\n'
  fi
  # FLEET_MAX_RUNNING, for the cap a restored box is put back under.
  tick_conf_knobs
  for name in "${reset_targets[@]}"; do
    if ! box_exists "$name"; then
      echo "  $name: not present — reset FAILED"
      failed=$((failed + 1)); failed_names="${failed_names}${failed_names:+, }$name"
      continue
    fi
    # Under --all the weekly cycle leaves a paused box exactly as paused — the
    # daily restart's rule (#759): nothing starts a paused box but `crew
    # resume`, and a reset by name is the operator asking for this one.
    if [ "${RESET_ALL:-0}" -eq 1 ] && intent_held "$name"; then
      echo "  $name: $(intent_of "$name") by the operator — left alone"
      continue
    fi
    # A STOPPED BOX REFUSES THE CUT AND NOT THE RESTORE, because only the cut
    # needs to look inside: it reads the vendor login, the engine stamp and
    # the root filesystem through the box, and runs the reaper in it. The
    # restore reads none of them — the recorded version and the stale mark are
    # host-side files and the live comparison is a guarded backstop — and
    # `restore_box`'s first act is to stop the box anyway. Refusing there was
    # gratuitous and inconsistent with the sibling verb, which answers this
    # same state by starting the box (`cmd_restart`: "already stopped").
    if [ "$(box_state "$name")" = stopped ]; then
      if [ "$cut" -eq 1 ]; then
        echo "  $name: REFUSED — stopped; a cut reads its login, its engine and its disk from inside it. Start it first with: box start $name"
        failed=$((failed + 1)); failed_names="${failed_names}${failed_names:+, }$name"
        continue
      fi
      # No drain gate: a stopped box runs no duty tick, so there is no lock to
      # respect and probing it could only answer `unreadable` — which the gate
      # correctly reads as busy, and which would skip a box that is plainly free.
      echo "  $name: already stopped; restoring"
    # D6, both paths: a reset destroys in-flight work exactly as a restart
    # does, and the cut takes the duty lock through the reaper besides.
    elif ! reset_drain_gate "$name" "$force_seconds" "$([ "$cut" -eq 1 ] && echo cut || echo restore)"; then
      skipped=$((skipped + 1)); skipped_names="${skipped_names}${skipped_names:+, }$name"
      continue
    fi
    if [ "$cut" -eq 1 ]; then
      if cut_box "$name"; then done_n=$((done_n + 1))
      else failed=$((failed + 1)); failed_names="${failed_names}${failed_names:+, }$name"; fi
    else
      if restore_box "$name"; then done_n=$((done_n + 1))
      else
        failed=$((failed + 1)); failed_names="${failed_names}${failed_names:+, }$name"
        if restage_owed_failed "$name"; then held_names="${held_names}${held_names:+, }$name"
        elif restage_owed "$name"; then owed_names="${owed_names}${owed_names:+, }$name"; fi
      fi
    fi
  done
  echo
  if [ "$cut" -eq 1 ]; then
    echo "reset --cut: $done_n cut, $skipped skipped-busy, $failed failed"
  else
    echo "reset: $done_n restored, $skipped skipped-busy, $failed failed"
  fi
  [ -z "$skipped_names" ] || echo "  skipped: $skipped_names"
  [ -z "$failed_names" ] || echo "  failed: $failed_names"
  [ -z "$held_names" ] || echo "  held, not re-staged with the fleet's repository (#1014): $held_names"
  [ -z "$owed_names" ] || echo "  not started, their re-stage retried at their next start (#1014): $owed_names"
  if [ "$failed" -ne 0 ]; then return "$EXIT_BOX_FAILED"; fi
  if [ "$skipped" -ne 0 ]; then return "$EXIT_SKIPPED_BUSY"; fi
}

# The last command is the status source returns, under set -e (#1058).
:
