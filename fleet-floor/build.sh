#!/usr/bin/env sh
# Build the floor's two pages from src/ (#932). No build tools, no network:
# concatenation, base64 and sha256 only, and deterministic — the same tree
# always builds the same bytes (CI's freshness check rebuilds and diffs both).
#
#   index.html        Fleet World, the floor's desktop page, served at `/`:
#                     the world (src/world/) under the HUD (src/body.html,
#                     src/style.css, src/app.js). three.js r146 is vendored in
#                     vendor/three/ and loaded from beside the page; the models
#                     and textures are assets/, listed in the page and in
#                     assets/manifest.json with their sizes and sha256s.
#   phone/index.html  the phone app, served at `/phone/`: the same HUD with
#                     no world — fleets → members → member (src/phone/).
set -eu
cd "$(dirname "$0")"

sha256() { if command -v sha256sum >/dev/null 2>&1; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }

# three.js is pinned: the files must be the ones SHA256SUMS names.
( cd vendor/three
  while read -r sum f; do
    [ "$(sha256 "$f" | cut -c1-64)" = "$sum" ] || { echo "build.sh: vendor/three/$f does not match SHA256SUMS" >&2; exit 1; }
  done < SHA256SUMS )

# The HUD's three faces (#930): Chakra Petch for display, IBM Plex Sans and
# Mono for text — Latin subsets, SIL Open Font License (src/fonts/OFL-*.txt).
# Registered from bytes with the FontFace API: the pages are served under a
# CSP whose font-src is 'self', which would refuse a data: URL in @font-face,
# and a FontFace built from an ArrayBuffer fetches nothing.
fonts() {
  printf '(function(){if(!window.FontFace||!document.fonts)return;function b(s){var t=atob(s),u=new Uint8Array(t.length);for(var i=0;i<t.length;i++)u[i]=t.charCodeAt(i);return u.buffer;}\n'
  for f in src/fonts/*.woff2; do
    n="$(basename "$f" .woff2)"; w="${n##*-}"; fam="${n%-*}"
    case "$fam" in
      chakra-petch) fam="Chakra Petch" ;; ibm-plex-sans) fam="IBM Plex Sans" ;; ibm-plex-mono) fam="IBM Plex Mono" ;;
    esac
    printf "try{var f=new FontFace('%s',b('" "$fam"
    base64 <"$f" | tr -d '\n'
    printf "'),{weight:'%s',style:'normal',display:'swap'});document.fonts.add(f);f.load();}catch(e){}\n" "$w"
  done
  printf '})();\n'
}

# The assets, by name, size and content: the collector's allowlist, and the
# name of the browser's asset cache (it changes whenever an asset does).
manifest() {
  find assets -maxdepth 1 -type f \( -name '*.glb' -o -name '*.webp' \) -printf '%f\n' | LC_ALL=C sort | while read -r f; do
    printf '%s %s %s\n' "assets/$f" "$(wc -c < "assets/$f" | tr -d ' ')" "$(sha256 "assets/$f" | cut -c1-64)"
  done
}
MAN="$(manifest)"
VER="$(printf '%s\n' "$MAN" | sha256 | cut -c1-10)"
{
  printf '{\n "ver": "%s",\n "assets": [\n' "$VER"
  printf '%s\n' "$MAN" | awk 'BEGIN{n=0}{if(n++)printf(",\n");printf("  {\"name\": \"%s\", \"bytes\": %s, \"sha256\": \"%s\"}",$1,$2,$3)}END{printf("\n")}'
  printf ' ]\n}\n'
} > assets/manifest.json

# ---- index.html: the world ---------------------------------------------------
{
  printf '<!doctype html>\n<html lang="en">\n<head>\n'
  printf '<meta charset="utf-8">\n'
  printf '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
  printf '<title>Fleet World</title>\n'
  # First, before anything loads: the old addresses, phones, file://.
  printf '<script>\n'
  cat src/world/route.js
  printf '</script>\n<style>\n'
  cat src/style.css
  cat src/world/world.css
  printf '\n</style>\n</head>\n<body class="fleetworld">\n'
  cat src/world/world.html
  cat src/body.html
  for v in three.min.js GLTFLoader.js SkeletonUtils.js; do
    printf '<script src="vendor/three/%s"></script>\n' "$v"
  done
  # The flag app.js reads (WORLDPAGE): set before it runs.
  printf '<script>window.FLEETWORLD={};</script>\n'
  printf '<script>\n'
  fonts
  printf '</script>\n'
  printf '<script>\n'
  cat src/app.js
  printf '\n</script>\n<script>\n'
  printf 'var WORLD_MANIFEST={ver:"%s",files:[' "$VER"
  printf '%s\n' "$MAN" | awk 'BEGIN{n=0}{if(n++)printf(",");printf("[\"%s\",%s]",$1,$2)}'
  printf ']};\n'
  # One strict closure for every world module, in src/world/MODULES order.
  printf '(function(){"use strict";\n'
  cat src/world/demo.js
  while read -r m; do cat "src/world/$m"; printf '\n'; done < src/world/MODULES
  printf '})();\n</script>\n</body>\n</html>\n'
} > index.html
echo "built index.html ($(wc -c < index.html) bytes, $(printf '%s\n' "$MAN" | wc -l | tr -d ' ') assets)"

# ---- phone/index.html: the phone app -----------------------------------------
mkdir -p phone
{
  printf '<!doctype html>\n<html lang="en">\n<head>\n'
  printf '<meta charset="utf-8">\n'
  printf '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
  printf '<title>Fleet Floor</title>\n'
  printf '<script>\n'
  cat src/phone/route.js
  printf '</script>\n<style>\n'
  cat src/style.css
  cat src/phone/phone.css
  printf '\n</style>\n</head>\n<body class="phonepage">\n'
  cat src/body.html
  # The flag app.js reads (PHONEPAGE): set before it runs.
  printf '<script>window.FLOORPHONE={};</script>\n'
  printf '<script>\n'
  fonts
  printf '</script>\n'
  printf '<script>\n'
  cat src/app.js
  printf '\n</script>\n</body>\n</html>\n'
} > phone/index.html
echo "built phone/index.html ($(wc -c < phone/index.html) bytes)"
