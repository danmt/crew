#!/usr/bin/env bash
# fleet-floor/test/parts/page.sh — run.sh's page part (#1066): the walk-count ledger, the browser walk and DEMO.
# Its own entry, so `shellcheck -x` on it follows only this part's files.
# Run it as `run.sh --part page`; run directly, it supervises its own reaping.
# Its body moved from run.sh verbatim, the `if [ "$PART" = ... ]` blocks too.
# shellcheck source-path=SCRIPTDIR/..
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FLOOR="$(dirname "$HERE")"
# Whatever this part starts dies with it (shared/test/reap.sh): run.sh
# --part already supervises the process this script runs in; run on its own,
# the part supervises itself.
if [ -z "${CREW_TEST_REAP_TOKEN:-}" ]; then
  # shellcheck source=shared/test/reap.sh
  source "$(dirname "$FLOOR")/shared/test/reap.sh"
  test_reap_supervise "$@"
fi

BROWSER=1
while [ $# -gt 0 ]; do
  case "$1" in
    --no-browser) BROWSER=0 ;;
    *) echo "parts/page.sh: unknown argument: $1 (see run.sh --help)" >&2; exit 2 ;;
  esac
  shift
done
PART=page
# shellcheck source=lib.sh
source "$HERE/lib.sh"

boot_main_collector

export PORT USER PASSWD TMP
# ---- browser -------------------------------------------------------------
# walk_count_verdict LOG RECORDED — the browser walk's assertion count against
# the EXACT green count recorded at its call site below. One of:
#   missing        the log carries no '-- browser: N ok' line
#   below N        a block returned early: N checks ran, fewer than recorded
#   above N        the walk gained checks and the literal was not moved
#   exact N
# Both directions red (#655). Below is the drain this number exists to catch;
# above is not a defect in the change that grew the walk, it is the
# maintenance the number requires, and staying green on it is how the literal
# sat at 96 while the walk asserted 153. Kept outside the browser branch so the
# rows under it run in --no-browser too, on fake logs, never a real walk.
walk_count_verdict() {
  local n
  n="$(sed -n 's/.*-- browser: \([0-9]*\) ok.*/\1/p' "$1" | tail -1)"
  if [ -z "$n" ]; then echo missing
  elif [ "$n" -lt "$2" ]; then echo "below $n"
  elif [ "$n" -gt "$2" ]; then echo "above $n"
  else echo "exact $n"
  fi
}
# walk_count_report LABEL VERDICT RECORDED — the row walk() prints for a verdict.
walk_count_report() {
  local label="$1" verdict="$2" recorded="$3"
  case "$verdict" in
    missing) fail "$label: reported its assertion count" "no '-- browser: N ok' line; the walk exited 0 without a summary" ;;
    below\ *) fail "$label: asserted enough to be meaningful" "only ${verdict#below } checks ran, expected >= $recorded — a block returned early" ;;
    above\ *) fail "$label: asserted exactly the recorded count" "the walk asserted ${verdict#above } checks and run.sh records $recorded: set the literal at this walk's call site to ${verdict#above } and add its ledger line. This is the upkeep the exact count asks for, not a defect in your change" ;;
    *) ok "$label: asserted ${verdict#exact } checks (exactly the recorded $recorded)" ;;
  esac
}
# ---- part: page (the ledger rows, with or without a browser) ---------------
if [ "$PART" = page ]; then
  echo
  echo "== browser walk count (#655)"
  WC_LOG="$TMP/walk-count.log"
  printf '  -- browser: 153 ok, 0 skipped, 0 failed\n' >"$WC_LOG"
  t "walk count: the recorded count passes" "exact 153" "$(walk_count_verdict "$WC_LOG" 153)"
  t "walk count: one above the recorded count reds" "above 153" "$(walk_count_verdict "$WC_LOG" 152)"
  t "walk count: one below the recorded count reds" "below 153" "$(walk_count_verdict "$WC_LOG" 154)"
  printf 'ok  something\n' >"$WC_LOG"
  t "walk count: a log with no summary line reds" "missing" "$(walk_count_verdict "$WC_LOG" 153)"
  printf '  -- browser: 9 ok\n  -- browser: 153 ok, 0 skipped, 0 failed\n' >"$WC_LOG"
  t "walk count: the last summary line is the one read" "exact 153" "$(walk_count_verdict "$WC_LOG" 153)"
  # The rows walk() prints, captured with ok/fail that only print, so they do
  # not count here: the above arm names the observed count and the edit it asks for, and
  # the below arm keeps the message it always had.
  wc_row() (
    ok()   { echo "ok   $1"; }
    fail() { echo "FAIL $1${2:+  — $2}"; }
    walk_count_report "w" "$1" "$2"
  )
  case "$(wc_row "above 154" 153)" in
    FAIL*"asserted 154 checks and run.sh records 153"*"set the literal"*"ledger line"*) ok "walk count: the above-count row names the count, the literal and the ledger line" ;;
    *) fail "walk count: the above-count row names the count, the literal and the ledger line" "$(wc_row "above 154" 153)" ;;
  esac
  case "$(wc_row "below 150" 153)" in
    "FAIL w: asserted enough to be meaningful  — only 150 checks ran, expected >= 153 — a block returned early") ok "walk count: the below-count row keeps its message" ;;
    *) fail "walk count: the below-count row keeps its message" "$(wc_row "below 150" 153)" ;;
  esac
  case "$(wc_row "exact 153" 153)" in
    ok*) ok "walk count: the exact row is an ok" ;;
    *) fail "walk count: the exact row is an ok" "$(wc_row "exact 153" 153)" ;;
  esac
fi

if [ "$BROWSER" -eq 1 ]; then
  if browser_ready; then
    # ---- part: page ----------------------------------------------------------
    if [ "$PART" = page ]; then
      # Run the walk, then check it actually ASSERTED something.
      #
      # "0 failed" is not the same as "it ran". A walk that finds no hostile box,
      # or returns early from a block, exits 0 having asserted a fraction of what
      # it claims to cover — which is how a suite goes green while the coverage
      # quietly drains out of it. The walk's own tail line reports its count, so
      # hold it to the count recorded here, EXACTLY (walk_count_verdict above):
      # a walk that gains or loses a permanent check moves the literal in the
      # same change, with its ledger line.
      walk() { # walk <label> <recorded-count> <args...>
        local label="$1" recorded="$2"; shift 2
        local log rc
        log="$TMP/walk-$(printf '%s' "$label" | tr -cd '[:alnum:]').log"
        node "$HERE/browser.js" "$@" 2>&1 | tee "$log"; rc="${PIPESTATUS[0]}"
        if [ "$rc" -ne 0 ]; then
          fail "$label" "see output above"
          return
        fi
        ok "$label"
        walk_count_report "$label" "$(walk_count_verdict "$log" "$recorded")" "$recorded"
      }
      # 30 -> 40 with the heartbeat/stuck/renew assertions, then -> 38 when the
      # renewal countdown was dropped and its four checks went with it, then -> 39
      # when the engine assertion split in two: a shape check that holds on any
      # fleet, and the exact-fixture check that only this run can make (#202).
      # Moved deliberately each time: the floor exists so a walk that silently
      # stops asserting cannot still exit 0, and it caught that removal. 39 -> 53
      # with #203's fourteen: the disarmed box and the genuinely silent one across
      # four readouts each plus a reachability check, and the paused box's four,
      # captured where the walk pauses one itself. 53 -> 61 with #190's seven: the
      # engine tile's integrity verdict on any fleet, the three fixture verdicts
      # rendering distinctly with a reachability check for each of the two new
      # boxes, and the guard that keeps the rescoped gh check from retiring
      # itself — the gh check is rescoped, not added, so it counts zero.
      #
      # Seven added to 53 is 60, and this said 61: the number was meant as the
      # walk's EXACT green count, measured, with the old floor's one check of
      # slack spent on purpose. A tripwire a check can be deleted under is not
      # one — with slack, removing an assertion still clears the floor, which is
      # precisely the silent drain this number exists to catch (#190's test plan
      # asks for that case by name). Until #655 the comparison was `-lt`, so the
      # "exact" was advisory and drifted (below); it is enforced now, both ways.
      # The count is deterministic in a green run: every conditional block here
      # is guarded by a check that fails when its box is unreachable, so a run
      # that asserts fewer than the recorded count is already red.
      # 61 -> 65 with #347's API-to-canvas exact-version pair, its two-width
      # cross-layer collision guard, and the room-HUD exact-version assertion.
      # 65 -> 74 with #204's nine: the hired tile's count and its command, the two
      # shape checks that hold on any fleet (nothing unhired is drawn, nothing
      # unmeasurable is dropped), the four fixture boxes that make the decision
      # table's rows bite by name, and the payload guard that keeps the filter
      # page-side. Three assertions were RENAMED rather than added — the roster
      # count, the unit tile and the reachability sweep now say "deployed" where
      # they said "declared" — so they count zero, and the floor moves by the nine
      # that are new. The DEMO floor is untouched: every one of the nine is inside
      # `if (LIVE)`, because DEMO has no collector and so no hired verdict.
      # 74 -> 80 with #312's chip vocabulary, the three named-fixture selections,
      # and both chip-to-tile count agreements. The shared vocabulary check also
      # runs in DEMO; its three mode-specific selections move that floor 10 -> 14.
      # 80 -> 81 with #489's one assertion per browser-walk width replacing the
      # old aggregate verdict. A missing width can no longer hide behind the other.
      # 81 -> 87 with #486's cross-layer six. Three on the sentence BEFORE the
      # click: the collector's wedge verdict reaching the page, the restart
      # confirmation naming the force path from it, and the reachable box that
      # must not be told it will be killed. Three on the sentence AFTER it: a
      # restart that escalated saying so, a graceful one claiming nothing of the
      # kind, and the force-stop verb not narrating itself twice. All six are
      # inside `if (LIVE)` — the first three read the payload this collector
      # serves at CREW_FLOOR_PING_FAILS=2, which DEMO has no collector for — so
      # the DEMO floor below is unmoved.
      #
      # 87 -> 96 with #486's round 2, which closes the gap between the sentence
      # and the request. Six on the mode: the wedged box authorising the force
      # path it was shown and the reachable one authorising only the gentle path
      # (a pair, because a plan whose words and mode disagree is the bug itself),
      # the console re-opened to drive the SHIPPED click rather than the hook,
      # that click putting a mode on the wire at all, and a refusal arriving as
      # the collector's words rather than as "HTTP 409" or as a failure. Three
      # more on the status line's failure path: a restart that killed the guest
      # and then could not start it saying so, a gentle failure claiming no kill,
      # and a force stop that itself failed not being reported as one. All nine
      # are inside `if (LIVE)`, so the DEMO floor below is again unmoved.
      #
      # 96 -> 153 with #655, and no coverage is added by it: the walk had been
      # asserting 153 while the `-lt` floor sat at 96, fifty-seven checks
      # accumulated across the landings since #486's round 2 that never moved
      # the literal. #655 makes the comparison exact, so the next one must.
      # Measured on main at abf6d68 (ci-floor run 41882224938) and again on the
      # PR head; browser.js is unchanged by #655.
      #
      # 153 -> 158 with #870/#874. The registries are pages now: the fleet's
      # page gains its own-address row (the Esc row became the Floor tab's, a
      # rename), and a refused Add on #/repositories gains four — said beside
      # it in red, with the collector's reason, the typed value kept, and the
      # list unchanged. All inside `if (LIVE)`; the DEMO floor is unmoved.
      #
      # 158 -> 147 with #932. The page is the world: the walk opens the
      # fleet's building and reaches each member from what the building offers
      # (its droid, or the overflow strip past the ten seats). Gone with the 2D
      # renderer: the canvas byline and its two widths, the god view's seven
      # headroom rows, the state chips' vocabulary, bounds and operability, and
      # the scroll-order row. Restated on the HUD rather than dropped: the chip
      # selections and chip/tile agreements are the shipped state split against
      # the tiles (FLOORDEV.states), the layout-order row is the overflow
      # strip's roster order, and a real droid click opening its own console is
      # new. Everything inside the console is unchanged.
      #
      # 147 -> 146 with #1014. A member has no scope of its own. Five checks
      # went: the inherit/override label, the inherit action, switches rather
      # than a free field, one switch per repository, and every switch on for
      # an inheriting box. Four came: the fleet's label on both lists, no
      # inherit, override or selection control, the work list naming the
      # fleet's one FLEET_REPO, and at most one repository. Inside `if (LIVE)`; the DEMO floor is unmoved.
      walk "browser walk" 146 "http://127.0.0.1:$PORT/" "$TMP/shots" "$USER" "$PASSWD"
      # DEMO is a shipped mode, not a fallback. It was `open index.html` with no
      # collector and every control disabled; there is no file:// mode now
      # (#932), and DEMO is the world's sandbox (?demo=1) on the served page:
      # its split and tiles agree, and a control sends nothing to a collector.
      # 21 -> WALK_DEMO with #932.
      walk "browser walk (DEMO mode)" 20 "http://127.0.0.1:$PORT/?demo=1" "$TMP/shots-demo" "$USER" "$PASSWD"

      # motion.js (#226) held the 2D portrait pipeline to its claims (stable
      # stills, bounded motion, reproducible dev renders). That pipeline is
      # retired with the 2D renderer (#932); the world's own frame budget and
      # warm-up are world-stress.js's and world.js's.
    fi
  fi
fi

finish
