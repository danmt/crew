# cli/lib/logins.sh — logins and the credential pool: crew logout, login and
# creds.
# Sourced by cli/crew; no module runs on its own (#1058).
# shellcheck shell=bash


# --- logout (#898) ----------------------------------------------------------------
# A member's login REMOVED from its box: the operator's call. The service's
# pool entry is unassigned too, so nothing sets it again behind them; the
# member cannot work until a login is set (crew login, the pool), and the host
# tick does not wake it meanwhile.
cmd_logout() {
  max_args logout 2 "$@"
  local b="${1:-}" svc="${2:-}" id out
  { [ -n "$b" ] && [ -n "$svc" ]; } || usage_error "usage: $(synopsis_of logout)"
  case "$svc" in gh|agent|tg) ;; *) usage_error "the service is gh, agent or tg" ;; esac
  member_guard logout "$b"
  for id in $(roster_creds_of "$b"); do
    [ "${id%%:*}" = "$svc" ] || continue
    ( creds_unassign "$b" "$id" ) >/dev/null 2>&1 && echo "  $b: $id unassigned, so the pool does not set it again"
  done
  logout_mark "$b" "$svc" owed || die "could not record the removal"
  creds_journal logout "$svc" "box=$b"
  if [ "$(box_state "$b")" = running ]; then
    if out="$(bxpipe "$b" "$(host_credentials_remove_sh)" "$svc"$'\n' 2>&1)"; then
      logout_mark "$b" "$svc" applied
      pool_forget_delivered "$b" "$svc"
      echo "  $b: $(printf '%s\n' "$out" | tail -1)"
    else
      echo "  $b: $(printf '%s\n' "$out" | tail -1)"; return 1
    fi
  else
    echo "  $b: not running — the $svc login is removed at its next start, before anything runs"
  fi
  [ "$svc" = tg ] || echo "  $b: it cannot work until a $svc login is set again (crew login $b $svc, or the pool); the host tick does not wake it meanwhile"
}

# --- login (#765) ---------------------------------------------------------------
# A member's credential, SET and never read: the secret is read from stdin (or
# without echo from a terminal), handed to the box as stdin of the one
# credentials shell the floor's button runs too, and forgotten. The reply is
# the box's verdict; the journal says who set which kind, never the secret.
cmd_login() {
  max_args login 3 "$@"
  local b="${1:-}" svc="${2:-}" kind="${3:-}" agent kinds secret verdict rc=0
  { [ -n "$b" ] && [ -n "$svc" ]; } || usage_error "usage: $(synopsis_of login)"
  need_box
  require_operator_config "crew login"
  box_exists "$b" || die "no box named '$b' — 'crew status' lists the roster"
  read -r agent _ <<<"$(roster_line "$b")"
  case "$svc" in
    gh) kind="${kind:-token}"; kinds=token ;;
    agent)
      kinds="$(credentials_kinds "$agent")"
      [ -n "$kinds" ] || die "$b runs '$agent', whose profile declares no credential the host may set"
      kind="${kind:-${kinds%% *}}" ;;
    *) usage_error "the service is gh or agent (usage: $(synopsis_of login))" ;;
  esac
  case " $kinds " in *" $kind "*) ;; *) usage_error "$svc on $b takes: $kinds" ;; esac
  [ "$(box_state "$b")" = running ] || die "$b is not running — start it first (box start $b); a credential is written onto the live box"
  if [ -t 0 ]; then
    case "$kind" in *-json) die "a $kind is a file: pipe it in — crew login $b $svc $kind < the-file.json" ;; esac
    read -rs -p "$b: $svc $kind (not echoed, never read back): " secret; echo >&2
  else
    secret="$(cat)"
  fi
  [ -n "$secret" ] || die "nothing read — nothing set"
  # The agent half reads the box's own profile, which `crew hire` installs:
  # before it there is nothing to set it against (round 10).
  # Asked as a word, so a guest that does not answer is not mistaken for an
  # unhired one (round 11).
  if [ "$svc" = agent ]; then
    # The LAST line: a login shell's profile may print a banner first (round 12).
    case "$(bxn "$b" 'if test -r ~/duty/conf/instance.conf; then echo hired; else echo unhired; fi' 2>/dev/null | tr -d '\r' | tail -1)" in
      hired) ;;
      unhired) die "$b is not hired yet — its agent credential is set against the profile hire installs: crew hire $b, then crew login $b agent" ;;
      *) die "$b did not answer — nothing set (is its guest up? $(box_shell_hint "$b"))" ;;
    esac
  fi
  verdict="$(bxpipe "$b" "$(host_credentials_set_sh)" "$(printf '%s %s\n%s\n' "$svc" "$kind" "$secret")" 2>&1 \
    | tr -d '\r' | tail -1)" || rc=$?
  secret=""
  [ "$rc" -ne 0 ] || case "$verdict" in *"NOT logged in"*|*refused*|*"nothing set"*) rc=1 ;; esac
  printf '%s actor=cli:%s box=%s service=%s kind=%s ok=%s verdict=%s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" \
    "${USER:-?}" "$b" "$svc" "$kind" "$([ "$rc" -eq 0 ] && echo yes || echo no)" "${verdict:-none}" \
    >>"$CONFIG_DIR/.credentials-journal.log" 2>/dev/null \
    || echo "  $b: NOTE — the credentials journal could not be written ($CONFIG_DIR/.credentials-journal.log)"
  echo "  $b: ${verdict:-no answer from the box}"
  # A login set again lifts the operator's removal of it (#898).
  [ "$rc" -ne 0 ] || logout_lift "$b" "$svc"
  [ "$rc" -eq 0 ]
}

# --- crew creds: the host credential pool (#774) ------------------------------
# Set ONCE on the host, assigned per member on its roster line, carried to the
# box by the system: at hire, at the host tick's wake, after a reset, and at
# once to every running member when an entry is rotated. Write-only: nothing
# here prints a secret. The mechanics are shared/lib/host/pool.sh.

# creds_read_secret LABEL KIND — the secret, from a tty (not echoed) or stdin.
creds_read_secret() {
  local secret
  if [ -t 0 ]; then
    case "$2" in *-json) die "a $2 is a file: pipe it in — crew creds … < the-file.json" ;; esac
    read -rs -p "$1 (not echoed, never read back): " secret; echo >&2
  else
    secret="$(cat)"
  fi
  [ -n "$secret" ] || die "nothing read — nothing set"
  printf '%s' "$secret"
}

# creds_gh_login TOKEN — the login a PAT answers as, asked of GitHub from the
# host with the token in this one call's environment and nowhere else.
creds_gh_login() {
  GH_TOKEN="$1" GH_HOST=github.com gh api user --jq .login 2>/dev/null | tr -d '\r\n'
}

# creds_roster_set NAME LIST — rewrite NAME's roster line with `creds=LIST`
# (or without the token when LIST is empty). Every other line — comments,
# blanks, other members — is kept byte for byte; the write is atomic and keeps
# the file's mode, written where a symlinked roster really lives.
creds_roster_set() {
  local name="$1" list="$2" target tmp
  target="$(readlink -f "$ROSTER")"
  tmp="$(mktemp "$(dirname "$target")/.roster.XXXXXX")" || return 1
  awk -v n="$name" -v l="$list" '
    /^[[:space:]]*(#|$)/ { print; next }
    $1 == n {
      out = ""
      for (i = 1; i <= NF; i++) if ($i !~ /^creds=/) out = out (out == "" ? "" : " ") $i
      if (l != "") out = out "  creds=" l
      print out; next
    }
    { print }' "$target" >"$tmp" || { rm -f "$tmp"; return 1; }
  chmod --reference="$target" "$tmp" 2>/dev/null || true
  mv -f "$tmp" "$target"
}

# creds_tg_bot TOKEN — the username a Telegram bot token answers as, asked of
# Telegram's getMe from the host. The token rides curl's config on stdin, so
# it is in no argv; nothing when Telegram refuses it or does not answer.
creds_tg_bot() {
  local me
  me="$(printf 'url = "https://api.telegram.org/bot%s/getMe"\n' "$1" | curl -sS -m 20 -K - 2>/dev/null)" || me="" # Decision-path empty fallback: no answer is no bot, and the caller refuses it
  case "$me" in *'"ok":true'*) ;; *) return 0 ;; esac
  printf '%s' "$me" | jq -r '.result.username // empty' 2>/dev/null | tr -d '\r\n'
}

creds_journal() { # ACTION ENTRY [DETAIL]
  printf '%s actor=cli:%s pool=%s entry=%s%s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" \
    "${USER:-?}" "$1" "$2" "${3:+ $3}" >>"$CONFIG_DIR/.credentials-journal.log" 2>/dev/null || true
}

cmd_creds() {
  local sub="${1:-list}"; shift || true
  require_operator_config "crew creds"
  case "$sub" in
    list) creds_list "$@" ;;
    add) creds_add "$@" ;;
    rotate) creds_rotate "$@" ;;
    chat) creds_chat "$@" ;;
    rm) creds_rm "$@" ;;
    assign) creds_assign "$@" ;;
    unassign) creds_unassign "$@" ;;
    push) creds_push "$@" ;;
    *) usage_error "usage: $(synopsis_of creds)" ;;
  esac
}

# creds_list_json — the listing, machine-readable, for the floor (#780): every
# entry with its record (never the value), every roster member with its
# assignment, and per assigned member its last verdict and whether it owes the
# entry's current value. Built in jq from the pool's own files, so the floor
# reads exactly what the CLI's listing reads.
creds_list_json() {
  local id members_json entries="" m line
  while read -r id; do
    [ -n "$id" ] || continue
    members_json="$(while read -r m; do
        [ -n "$m" ] || continue
        line="$(awk -v e="$id" '$1 == e {print; exit}' "$(pool_dir)/verdicts/$m" 2>/dev/null)"
        jq -nc --arg box "$m" --arg line "$line" --argjson stale "$(pool_is_stale "$m" "$id" && echo true || echo false)" \
          '($line | split(" ")) as $f
           | {box: $box, owes: $stale,
              verdict: (if $line == "" then null else {at: $f[1], ok: ($f[2] == "ok"), text: ($f[3:] | join(" "))} end)}'
      done < <(pool_members_of "$id") | jq -sc .)"
    entries="$entries$(jq -nc --arg id "$id" --arg kind "$(pool_meta "$id" kind)" --arg agent "$(pool_meta "$id" agent)" \
      --arg login "$(pool_meta "$id" login)" --arg set_at "$(pool_meta "$id" set_at)" --argjson members "$members_json" \
      '{id: $id, service: ($id | split(":")[0]), name: ($id | split(":")[1:] | join(":")),
        kind: $kind, agent: $agent, login: $login, set_at: $set_at, members: $members}')"$'\n'
  done < <(pool_entries)
  jq -n --arg pool "$(pool_dir)" --arg tg_chat "$(pool_tg_chat)" --argjson entries "$(printf '%s' "$entries" | jq -sc .)" \
    --argjson roster "$(while read -r m agent _; do
        [ -n "$m" ] || continue
        jq -nc --arg box "$m" --arg agent "$agent" --arg creds "$(roster_creds_of "$m" | paste -sd, -)" \
          '{box: $box, agent: $agent, creds: ($creds | split(",") | map(select(. != "")))}'
      done < <(read_roster) | jq -sc .)" \
    '{pool: $pool, tg_chat: $tg_chat, entries: $entries, members: $roster}'
}

creds_list() {
  if [ "${1:-}" = --json ]; then creds_list_json; return; fi
  [ "$#" -eq 0 ] || usage_error "usage: crew creds list [--json]"
  local id members m v fails n=0 who
  echo "credential pool: $(pool_dir) (write-only — no value is ever shown)"
  if [ -n "$(pool_tg_chat)" ]; then
    echo "  telegram group chat: $(pool_tg_chat) (every tg entry delivers it)"
  elif [ -n "$(pool_entries | grep '^tg:' || true)" ]; then
    echo "  telegram group chat: NOT SET — no tg entry can be delivered until it is: crew creds chat <chat-id>"
  fi
  while read -r id; do
    [ -n "$id" ] || continue
    n=$((n + 1))
    case "${id%%:*}" in
      gh) who="answers as $(pool_meta "$id" login)" ;;
      tg) who="telegram bot @$(pool_meta "$id" login)" ;;
      *) who="$(pool_meta "$id" agent) $(pool_meta "$id" kind)" ;;
    esac
    printf '  %-28s %-34s set %s\n' "$id" "$who" "$(pool_meta "$id" set_at)"
    members="$(pool_members_of "$id")"
    fails=""
    if [ -z "$members" ]; then
      echo "      assigned to: nobody"
    else
      while read -r m; do
        v="$(awk -v e="$id" '$1 == e {print $3 " " $2; exit}' "$(pool_dir)/verdicts/$m" 2>/dev/null)"
        if pool_is_stale "$m" "$id"; then v="${v:+$v; }owes the current value (it gets it when it is next up)"; fi
        echo "      $m: ${v:-not delivered yet}"
        case "$v" in fail*) fails="$fails${fails:+, }$m" ;; esac
      done <<<"$members"
    fi
    # Said ONCE on the entry, naming every member it feeds (#774): an expired
    # token is one problem, not N.
    [ -z "$fails" ] || echo "      ⚠ refused on: $fails — rotate it: crew creds rotate $id"
  done < <(pool_entries)
  [ "$n" -gt 0 ] || echo "  (empty — add one: crew creds add gh <name>, crew creds add agent <name> <agent>, or crew creds add tg <name>)"
}

creds_add() {
  local svc="${1:-}" name="${2:-}" agent="${3:-}" kind="${4:-}" id secret login="" kinds
  if [ -z "$svc" ] || [ -z "$name" ]; then usage_error "usage: crew creds add gh <name> | add agent <name> <agent> [<kind>] | add tg <name>"; fi
  id="$svc:$name"
  pool_entry_valid "$id" || usage_error "an entry is gh:<name>, agent:<name> or tg:<name>, the name letters, digits, . _ - (64 at most)"
  pool_entry_exists "$id" && die "$id is already in the pool — rotate it: crew creds rotate $id"
  case "$svc" in
    gh)
      [ -z "$agent" ] || usage_error "usage: crew creds add gh <name>"
      kind=token
      secret="$(creds_read_secret "$id: a GitHub personal access token" token)"
      command -v gh >/dev/null 2>&1 \
        || { secret=""; die "gh is not installed on this host for the $(id -un) account, so the token for $id could not be checked — install gh system-wide (apt-get install gh); nothing stored"; }
      login="$(creds_gh_login "$secret")" || login="" # Decision-path empty fallback: a token GitHub refuses has no login, and is refused just below
      [[ "$login" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,38})$ ]] \
        || { secret=""; die "GitHub refused the token for $id — nothing stored"; } ;;
    agent)
      [ -n "$agent" ] || usage_error "usage: crew creds add agent <name> <agent> [<kind>]"
      kinds="$(credentials_kinds "$agent")"
      [ -n "$kinds" ] || die "agent '$agent' declares no credential the host may set"
      kind="${kind:-${kinds%% *}}"
      case " $kinds " in *" $kind "*) ;; *) usage_error "agent $agent takes: $kinds" ;; esac
      secret="$(creds_read_secret "$id: $agent $kind" "$kind")" ;;
    tg)
      [ -z "$agent" ] || usage_error "usage: crew creds add tg <name> (the group chat is the fleet's: crew creds chat <chat-id>)"
      kind=bot
      secret="$(creds_read_secret "$id: a Telegram bot token" bot)"
      login="$(creds_tg_bot "$secret")" || login="" # Decision-path empty fallback: a token Telegram refuses has no bot, and is refused just below
      [[ "$login" =~ ^[A-Za-z0-9_]{1,64}$ ]] \
        || { secret=""; die "Telegram refused the token for $id (getMe), or did not answer — nothing stored"; } ;;
  esac
  printf '%s' "$secret" | pool_put "$id" "$kind" "$agent" "$login" || { secret=""; die "could not write $id into $(pool_dir)"; }
  secret=""
  creds_journal add "$id" "kind=$kind${login:+ login=$login}"
  case "$svc" in
    tg) echo "pool: $id stored (bot @$login) — assign it: crew creds assign <box> $id"
        [ -n "$(pool_tg_chat)" ] || echo "pool: NOTE — the fleet has no Telegram group chat yet; set it before any box can get this: crew creds chat <chat-id>" ;;
    *) echo "pool: $id stored ($kind${login:+, answers as $login}) — assign it: crew creds assign <box> $id" ;;
  esac
}

creds_rotate() {
  [ "$#" -eq 1 ] || usage_error "usage: crew creds rotate <entry>"
  local id="$1" secret login kind agent m rc=0
  if ! pool_entry_valid "$id" || ! pool_entry_exists "$id"; then die "no pool entry $id — crew creds list"; fi
  kind="$(pool_meta "$id" kind)"; agent="$(pool_meta "$id" agent)"
  secret="$(creds_read_secret "$id: the new value" "$kind")"
  login=""
  if [ "${id%%:*}" = gh ]; then
    command -v gh >/dev/null 2>&1 \
      || { secret=""; die "gh is not installed on this host for the $(id -un) account, so the new token for $id could not be checked — install gh system-wide (apt-get install gh); the old value stands"; }
    login="$(creds_gh_login "$secret")" || login="" # Decision-path empty fallback: a token GitHub refuses has no login, and is refused just below
    [[ "$login" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,38})$ ]] \
      || { secret=""; die "GitHub refused the new token for $id — the old value stands"; }
    if [ "$login" != "$(pool_meta "$id" login)" ]; then
      echo "pool: NOTE — $id answered as $(pool_meta "$id" login) and now answers as $login"
    fi
  elif [ "${id%%:*}" = tg ]; then
    login="$(creds_tg_bot "$secret")" || login="" # Decision-path empty fallback: a token Telegram refuses has no bot, and is refused just below
    [[ "$login" =~ ^[A-Za-z0-9_]{1,64}$ ]] \
      || { secret=""; die "Telegram refused the new token for $id (getMe), or did not answer — the old value stands"; }
    if [ "$login" != "$(pool_meta "$id" login)" ]; then
      echo "pool: NOTE — $id was bot @$(pool_meta "$id" login) and is now bot @$login"
    fi
  fi
  printf '%s' "$secret" | pool_put "$id" "$kind" "$agent" "$login" || { secret=""; die "could not write $id"; }
  secret=""
  creds_journal rotate "$id"
  echo "pool: $id rotated"
  while read -r m; do
    [ -n "$m" ] || continue
    if [ "$(box_state "$m")" = running ]; then
      pool_fanout "$m" stale "rotate" "$id" || rc=1
    else
      echo "  $m: not running — it gets the new value when it is next up"
    fi
  done < <(pool_members_of "$id")
  return "$rc"
}

# chat [CHAT] — the fleet's Telegram group chat (#788): shown, or set. One
# chat for the whole fleet, delivered with whichever bot a member holds; a
# change reaches every running tg holder at once (each now owes its value),
# and a stopped one when it is next up.
creds_chat() {
  [ "$#" -le 1 ] || usage_error "usage: crew creds chat [<chat-id>]"
  local chat="${1:-}" id m rc=0
  if [ -z "$chat" ]; then
    if [ -n "$(pool_tg_chat)" ]; then echo "telegram group chat: $(pool_tg_chat)"; else echo "telegram group chat: not set (crew creds chat <chat-id>)"; fi
    return 0
  fi
  [[ "$chat" =~ $POOL_TG_CHAT_RE ]] || usage_error "'$chat' is not a Telegram chat id (digits, negative for a group — e.g. -1001234567890)"
  if [ "$chat" = "$(pool_tg_chat)" ]; then echo "telegram group chat: already $chat"; return 0; fi
  pool_tg_chat_set "$chat" || die "could not write the group chat into $(pool_dir)"
  creds_journal chat tg "chat=$chat"
  echo "pool: telegram group chat set to $chat"
  while read -r id; do
    [ -n "$id" ] || continue
    while read -r m; do
      [ -n "$m" ] || continue
      if box_exists "$m" && [ "$(box_state "$m")" = running ]; then
        pool_fanout "$m" stale "chat" "$id" || rc=1
      else
        echo "  $m: not running — it gets the new chat when it is next up"
      fi
    done < <(pool_members_of "$id")
  done < <(pool_entries | grep '^tg:' || true)
  return "$rc"
}

creds_rm() {
  [ "$#" -eq 1 ] || usage_error "usage: crew creds rm <entry>"
  local id="$1" members
  if ! pool_entry_valid "$id" || ! pool_entry_exists "$id"; then die "no pool entry $id — crew creds list"; fi
  members="$(pool_members_of "$id" | paste -sd, -)"
  [ -z "$members" ] || die "$id is assigned to $members — unassign it first (crew creds unassign <box> $id); the boxes keep the value they hold"
  rm -rf -- "$(pool_entry_path "$id")"
  creds_journal rm "$id"
  echo "pool: $id removed (no box held it by assignment)"
}

creds_assign() {
  [ "$#" -eq 2 ] || usage_error "usage: crew creds assign <box> <entry>[,<entry>]"
  local box="$1" add="$2" line agent id merged="" conflict svc seen=""
  line="$(roster_line "$box")"
  [ -n "$line" ] || die "$box is not on the roster ($ROSTER) — a pool assignment is a roster line's"
  read -r agent _ <<<"$line"
  # One entry per service, and the new one of a service replaces the old: a
  # member answers as ONE login and runs ONE agent credential.
  for id in ${add//,/ }; do
    pool_entry_valid "$id" || usage_error "'$id' is not an entry (gh:<name>, agent:<name> or tg:<name>)"
    svc="${id%%:*}"
    case " $seen " in *" $svc "*) usage_error "two $svc entries for $box — a member answers as one login, runs one agent credential and notifies through one bot" ;; esac
    seen="$seen $svc"
  done
  for id in $(roster_creds_of "$box"); do
    case " $seen " in *" ${id%%:*} "*) continue ;; esac
    merged="$merged${merged:+,}$id"
  done
  merged="$merged${merged:+,}$add"
  for id in ${merged//,/ }; do
    pool_entry_exists "$id" || die "no pool entry $id — crew creds list"
    if [ "${id%%:*}" = agent ] && [ "$(pool_meta "$id" agent)" != "$agent" ]; then
      die "$id is a $(pool_meta "$id" agent) credential and $box runs $agent"
    fi
    conflict="$(pool_gh_conflict "$box" "$id")"
    if [ -n "$conflict" ]; then
      die "$id already feeds ${conflict%% *}, which works ${conflict#* } as $box would — one login on one repository reads the other's claims and pull requests as its own and cannot review them (the rule is per repository: give $box its own gh entry)"
    fi
  done
  fleetconf_with_lock "$CONFIG_DIR" creds_roster_set "$box" "$merged" || die "$(fleetconf_failed $? "could not write $ROSTER")"
  creds_journal assign "$merged" "box=$box"
  echo "pool: $box assigned $merged"
  if box_exists "$box" && [ "$(box_state "$box")" = running ]; then
    pool_fanout "$box" stale "assign"
  else
    echo "  $box: not running — it gets them when it is next up"
  fi
}

creds_unassign() {
  if [ "$#" -lt 1 ] || [ "$#" -gt 2 ]; then usage_error "usage: crew creds unassign <box> [<entry>]"; fi
  local box="$1" drop="${2:-}" current kept id
  [ -n "$(roster_line "$box")" ] || die "$box is not on the roster ($ROSTER)"
  current="$(roster_creds_of "$box" | paste -sd, -)"
  kept=""
  for id in ${current//,/ }; do
    [ -z "$drop" ] || [ "$id" = "$drop" ] || { kept="$kept${kept:+,}$id"; continue; }
  done
  fleetconf_with_lock "$CONFIG_DIR" creds_roster_set "$box" "$kept" || die "$(fleetconf_failed $? "could not write $ROSTER")"
  creds_journal unassign "${drop:-all}" "box=$box"
  echo "pool: $box ${kept:+now assigned $kept}${kept:-assigned nothing from the pool} — the box keeps the value it holds until it is set again"
}

# push BOX [--entries LIST] — the assigned entries (or LIST) onto a RUNNING box
# now. LIST reaches a box that is not on the roster: that is the drill's path,
# whose boxes are off every roster by construction (#51).
creds_push() {
  local box="" list=""
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --entries) need_value "$@"; list="$2"; shift 2 ;;
      -*) usage_error "usage: crew creds push <box> [--entries <entry>,...]" ;;
      *) [ -z "$box" ] || usage_error "usage: crew creds push <box> [--entries <entry>,...]"; box="$1"; shift ;;
    esac
  done
  [ -n "$box" ] || usage_error "usage: crew creds push <box> [--entries <entry>,...]"
  need_box
  box_exists "$box" || die "no box named '$box'"
  [ -n "$list" ] || [ -n "$(roster_line "$box")" ] || die "$box is not on the roster — name what to push: --entries <entry>,..."
  [ "$(box_state "$box")" = running ] || die "$box is not running — start it first (box start $box); a credential is written onto the live box"
  if [ -z "$list" ] && [ -z "$(roster_creds_of "$box")" ]; then
    echo "  $box: nothing assigned from the pool"
    return 0
  fi
  pool_fanout "$box" all "push" "$list"
}

# The last command is the status source returns, under set -e (#1058).
:
