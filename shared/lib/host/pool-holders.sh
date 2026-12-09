#!/usr/bin/env bash
# shared/lib/host/pool-holders.sh — what holds the storage pool (#993).
#
# Run BY THE OPERATOR, AS ROOT, on the host: btrfs answers what a subvolume
# holds exclusively only to root, and the guard (`crew disk`) runs as the
# service account. It reads, and changes nothing.
#
#   sudo bash pool-holders.sh [--pool <name>] [--mount <dir>] [--json] [--record <dir>]
#
# It itemizes the pool by holder, each with what it references (Total) and
# what deleting it alone would give back (Exclusive), from `btrfs filesystem
# du`:
#
#   instance     a VM's or container's own volume
#   snapshot     an instance snapshot (`armed`, `gold-*`, anything else)
#   image        a cached image
#   custom       a custom volume and its snapshots
#   orphan       a volume directory no instance or image owns any more
#
# and, per running VM, UNTRIMMED: the bytes its root.img holds on the pool
# beyond what the guest's own filesystem says it uses — space a guest freed and
# never discarded (`crew disk trim` gives it back). Then the filesystem's own
# account (`btrfs filesystem usage`): chunks allocated but not filled, and
# metadata. What is left after all of it is printed as UNEXPLAINED, never
# spread across the rest.
#
# --record <dir> writes holders.json there (mode 0644): pass the state dir
# `crew disk` names, and `crew disk` and `crew status` read each snapshot's
# exclusive size from it where incus cannot give one.
#
# Not btrfs: the instances and images incus lists are named, sizes from incus.
set -euo pipefail

POOL=""; MNT=""; JSON=0; RECORD=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --pool) POOL="${2:?--pool needs a name}"; shift 2 ;;
    --mount) MNT="${2:?--mount needs a dir}"; shift 2 ;;
    --json) JSON=1; shift ;;
    --record) RECORD="${2:?--record needs a dir}"; shift 2 ;;
    -h|--help) sed -n '2,31p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "pool-holders: unknown argument '$1' (--help)" >&2; exit 2 ;;
  esac
done
# CREW_POOL_HOLDERS_NOROOT: the suites' fixtures, which stub incus and btrfs.
if [ "$(id -u)" -ne 0 ] && [ -z "${CREW_POOL_HOLDERS_NOROOT:-}" ]; then
  echo "pool-holders: run as root (sudo): btrfs reads what a subvolume holds only for root" >&2
  exit 1
fi
command -v jq >/dev/null || { echo "pool-holders: jq is required" >&2; exit 1; }
command -v incus >/dev/null || { echo "pool-holders: incus is required" >&2; exit 1; }

[ -n "$POOL" ] || POOL="$(incus profile device get box-profile root pool 2>/dev/null </dev/null || true)"
[ -n "$POOL" ] || POOL=default
INFO="$(incus storage info "$POOL" --bytes </dev/null 2>/dev/null)" \
  || { echo "pool-holders: incus cannot read the pool '$POOL'" >&2; exit 1; }
field() { awk -F': *' -v k="$1" 'tolower($1) ~ k { gsub(/ /, "", $2); print $2; exit }' <<<"$INFO"; }
DRIVER="$(field driver)"; USED="$(field 'space used')"; TOTAL="$(field 'total space')"
[[ "$USED" =~ ^[0-9]+$ ]] || USED=0
[[ "$TOTAL" =~ ^[0-9]+$ ]] || TOTAL=0
[ -n "$MNT" ] || MNT="${INCUS_DIR:-/var/lib/incus}/storage-pools/$POOL"

# Every instance incus knows, keyed as the pool names its volume:
# "<project>_<name>", and "<name>" in the default project.
INSTANCES="$(incus list --all-projects --format json </dev/null 2>/dev/null || echo '[]')"
IMAGES="$(incus image list --all-projects --format json </dev/null 2>/dev/null || echo '[]')"
known_instance() { # VOLDIR → "project name status" or nothing
  jq -r --arg v "$1" '.[] | select(((if (.project // "default") == "default" then "" else .project + "_" end) + .name) == $v)
    | "\(.project // "default") \(.name) \(.status | ascii_downcase)"' <<<"$INSTANCES" | head -1
}
known_image() { jq -e --arg f "$1" 'any(.[]; .fingerprint == $f)' <<<"$IMAGES" >/dev/null 2>&1; }

# du_raw PATH — "total exclusive shared" bytes for PATH, from btrfs-filesystem(8):
# Total counts every reference (a block a snapshot shares is counted once per
# subvolume that sees it), Exclusive is held by PATH alone, and Set shared is
# what PATH's subvolumes share among themselves, counted once. What PATH
# occupies on disk is Exclusive + Set shared. A "-" (nothing shared) is 0.
du_raw() {
  btrfs filesystem du -s --raw "$1" 2>/dev/null \
    | awk 'NR == 2 { s = ($3 ~ /^[0-9]+$/) ? $3 : 0; print $1, $2, s; exit }'
}

ROWS=""
row() { ROWS="$ROWS$(jq -cn --arg c "$1" --arg n "$2" --arg inst "$3" --arg proj "$4" \
  --argjson t "${5:-null}" --argjson e "${6:-null}" --argjson alloc "${7:-null}" --argjson gu "${8:-null}" --arg note "${9:-}" \
  '{category: $c, name: $n, instance: (if $inst == "" then null else $inst end), project: (if $proj == "" then null else $proj end),
    total_bytes: $t, exclusive_bytes: $e, allocated_bytes: $alloc, guest_used_bytes: $gu,
    untrimmed_bytes: (if $alloc != null and $gu != null and $alloc > $gu then $alloc - $gu else null end),
    note: (if $note == "" then null else $note end)}')"$'\n'; }

if [ "$DRIVER" = btrfs ] && [ -d "$MNT" ]; then
  for kind in virtual-machines containers; do
    for d in "$MNT/$kind"/*/; do
      [ -d "$d" ] || continue
      vol="$(basename "$d")"
      read -r t e _s <<<"$(du_raw "$d")"
      read -r proj inst st <<<"$(known_instance "$vol")"
      alloc=null gu=null
      if [ "$kind" = virtual-machines ] && [ -f "$d/root.img" ]; then
        alloc="$(stat -c '%b %B' "$d/root.img" 2>/dev/null | awk '{ print $1 * $2 }')"
        [[ "$alloc" =~ ^[0-9]+$ ]] || alloc=null
        if [ "${st:-}" = running ]; then
          # A guest that does not answer is that VM's figure unknown, never
          # the whole run's end.
          gu="$(incus exec "$inst" --project "$proj" -- df -B1 --output=used / </dev/null 2>/dev/null | awk 'NR == 2 { print $1 }' || true)"
          [[ "$gu" =~ ^[0-9]+$ ]] || gu=null
        fi
      fi
      note=""
      [ "${st:-}" != running ] || [ "$gu" != null ] || note="untrimmed unknown: the guest did not answer df"
      if [ -n "${inst:-}" ]; then row instance "$vol" "$inst" "$proj" "${t:-}" "${e:-}" "$alloc" "$gu" "$note"
      else row orphan "$kind/$vol" "" "" "${t:-}" "${e:-}" "$alloc" null; fi
      inst="" proj="" st=""
    done
    for d in "$MNT/$kind-snapshots"/*/*/; do
      [ -d "$d" ] || continue
      snap="$(basename "$d")"; vol="$(basename "$(dirname "$d")")"
      read -r t e _s <<<"$(du_raw "$d")"
      read -r proj inst st <<<"$(known_instance "$vol")"
      if [ -n "${inst:-}" ]; then row snapshot "$inst/$snap" "$inst" "$proj" "${t:-}" "${e:-}"
      else row orphan "$kind-snapshots/$vol/$snap" "" "" "${t:-}" "${e:-}"; fi
      inst="" proj="" st=""
    done
  done
  for d in "$MNT/images"/*/; do
    [ -d "$d" ] || continue
    fp="$(basename "$d")"; fp="${fp%.block}"
    read -r t e _s <<<"$(du_raw "$d")"
    if known_image "$fp"; then row image "$fp" "" "" "${t:-}" "${e:-}"; else row orphan "images/$fp" "" "" "${t:-}" "${e:-}"; fi
  done
  for d in "$MNT/custom"/*/ "$MNT/custom-snapshots"/*/*/; do
    [ -d "$d" ] || continue
    read -r t e _s <<<"$(du_raw "$d")"
    row custom "${d#"$MNT/"}" "" "" "${t:-}" "${e:-}"
  done
  FS="$(btrfs filesystem usage -b "$MNT" 2>/dev/null || true)"
  fsfield() { awk -F':' -v k="$1" '$1 ~ k { sub(/^[ \t]+/, "", $2); split($2, a, /[ \t]+/); print a[1]; exit }' <<<"$FS"; }
  FS_ALLOC="$(fsfield 'Device allocated')"; FS_USED="$(fsfield '^ *Used')"
  read -r ALL_T ALL_E ALL_S <<<"$(du_raw "$MNT")"
else
  # Not btrfs, or no mount to read: name what incus knows, sizes from incus.
  while read -r proj inst; do
    [ -n "$inst" ] || continue
    u="$(incus query "/1.0/storage-pools/$POOL/volumes/virtual-machine/$inst/state?project=$proj" 2>/dev/null </dev/null | jq -r '.usage.used // empty' 2>/dev/null || true)"
    row instance "$inst" "$inst" "$proj" "${u:-null}" null
  done < <(jq -r '.[] | "\(.project // "default") \(.name)"' <<<"$INSTANCES")
  FS_ALLOC=""; FS_USED=""; ALL_T=""; ALL_E=""; ALL_S=""
fi

DOC="$(jq -n --arg rows "$ROWS" --arg pool "$POOL" --arg driver "$DRIVER" --arg mnt "$MNT" \
  --argjson used "$USED" --argjson total "$TOTAL" --arg fa "${FS_ALLOC:-}" --arg fu "${FS_USED:-}" \
  --arg at "$(date -u +%Y-%m-%dT%H:%M:%SZ)" --arg allt "${ALL_T:-}" --arg alle "${ALL_E:-}" --arg alls "${ALL_S:-}" '
  def num: if . == "" or . == null then null else (tonumber? // null) end;
  [$rows | split("\n")[] | select(length > 0) | fromjson] as $items
  | ($items | group_by(.category) | map({key: .[0].category,
      value: {n: length, total_bytes: ([.[].total_bytes // 0] | add), exclusive_bytes: ([.[].exclusive_bytes // 0] | add),
              untrimmed_bytes: ([.[].untrimmed_bytes // 0] | add)}}) | from_entries) as $by
  | ($allt | num) as $referenced
  | (if ($alle | num) != null then ($alle | num) + (($alls | num) // 0) else null end) as $ondisk
  | {at: $at, pool: $pool, driver: $driver, mount: $mnt, used_bytes: $used, total_bytes: $total,
     filesystem: {allocated_bytes: ($fa | num), used_bytes: ($fu | num),
                  chunk_slack_bytes: (if ($fa | num) != null and ($fu | num) != null then ($fa | num) - ($fu | num) else null end)},
     referenced_bytes: $referenced, exclusive_bytes: ($alle | num), set_shared_bytes: ($alls | num),
     on_disk_bytes: $ondisk, total_held_bytes: $ondisk,
     unexplained_bytes: (if $ondisk != null and $used > 0 then $used - $ondisk else null end),
     by_category: $by,
     untrimmed_bytes: ([$items[].untrimmed_bytes // 0] | add // 0),
     snapshots: ([$items[] | select(.category == "snapshot" and .exclusive_bytes != null) | {key: .name, value: .exclusive_bytes}] | from_entries),
     items: ($items | sort_by(-(.exclusive_bytes // 0)))}')"

if [ -n "$RECORD" ]; then
  mkdir -p "$RECORD"
  printf '%s\n' "$DOC" >"$RECORD/holders.json.tmp.$$"
  chmod 0644 "$RECORD/holders.json.tmp.$$"
  mv -f "$RECORD/holders.json.tmp.$$" "$RECORD/holders.json"
fi
if [ "$JSON" -eq 1 ]; then printf '%s\n' "$DOC"; exit 0; fi

jq -r '
  def h: if . == null then "?" else
    (if . < 0 then "-" else "" end) as $s | (if . < 0 then -. else . end) as $b
    | if $b >= 1073741824 then "\($s)\(($b / 1073741824 * 10 | floor) / 10)GiB"
      elif $b >= 1048576 then "\($s)\($b / 1048576 | floor)MiB" else "\($s)\($b)B" end end;
  def pad($n): tostring | . + (" " * ([$n - length, 0] | max));
  "pool \(.pool) (\(.driver)) at \(.mount): \(.used_bytes | h) used of \(.total_bytes | h)",
  "",
  "  \("HOLDER" | pad(10)) \("NAME" | pad(48)) \("TOTAL" | pad(9)) \("EXCLUSIVE" | pad(10)) UNTRIMMED",
  (.items[] | "  \(.category | pad(10)) \(.name | pad(48)) \(.total_bytes | h | pad(9)) \(.exclusive_bytes | h | pad(10)) \(if .note != null then .note elif .untrimmed_bytes == null then "" else (.untrimmed_bytes | h) end)"),
  "",
  "by holder (exclusive = what deleting it alone gives back):",
  (.by_category | to_entries[] | "  \(.key | pad(10)) \(.value.n) · total \(.value.total_bytes | h) · exclusive \(.value.exclusive_bytes | h)"),
  "",
  "untrimmed in running VMs: \(.untrimmed_bytes | h) (crew disk trim <box> discards it)",
  "on disk under the pool: \(.on_disk_bytes | h) (exclusive \(.exclusive_bytes | h) + shared once \(.set_shared_bytes | h); referenced \(.referenced_bytes | h), each shared copy counted); the filesystem has \(.filesystem.allocated_bytes | h) in chunks, \(.filesystem.used_bytes | h) filled (\(.filesystem.chunk_slack_bytes | h) allocated, not filled: btrfs balance -dusage=50 returns it)",
  "UNEXPLAINED: \(.unexplained_bytes | h) of the pool used is on disk under no subvolume read here (metadata, a subvolume outside the known paths)"' <<<"$DOC"
