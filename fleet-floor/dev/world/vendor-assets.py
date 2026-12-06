#!/usr/bin/env python3
"""Vendor Fleet World's models from the accepted prototype into fleet-floor/assets/.

    python3 fleet-floor/dev/world/vendor-assets.py <fleet-world/reference/fleet/m>

The prototype keeps each model as a JSON wrapper {gltf, bin64} with legacy
vendor-flavoured texture names (codex_*, grok_*, c7_*, leader_*). The world
ships binary .glb files named by ROLE (doc 09 §7.3), quantisation kept as it is
(meshopt compression is then decoded by dev/world/demesh.cjs: the page's CSP allows no WASM), with every texture a .webp beside them, renamed
by role and de-duplicated by content (the host buildings share one atlas).

Run once per asset change; build.sh then hashes assets/ into manifest.json.
Deterministic: the same inputs give byte-identical outputs."""
import base64, hashlib, json, os, shutil, struct, sys

SRC = sys.argv[1] if len(sys.argv) > 1 else "fleet-world/reference/fleet/m"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets")

# model wrapper -> shipped name (the role, or the building)
MODELS = {
    "builder.json": "builder", "reviewer.json": "reviewer", "triage.json": "triage",
    "leader.json": "planner", "sentinel.json": "sentinel", "mechanic.json": "mechanic",
    "workbench.json": "workbench",
    "v6/crew_room.json": "crew_room", "v6/crew_room_ext.json": "crew_room_ext",
    "host/planner_hq.json": "planner_hq", "host/planner_hq_ext.json": "planner_hq_ext",
    "host/sentinel_watch.json": "sentinel_watch", "host/sentinel_watch_ext.json": "sentinel_watch_ext",
    "host/mechanic_shop.json": "mechanic_shop", "host/mechanic_shop_ext.json": "mechanic_shop_ext",
}
# texture content shared by several buildings gets one neutral name
SHARED = {}


def tex_name(model, uri):
    stem = os.path.splitext(os.path.basename(uri))[0].lower()
    for old in sorted(("codex_", "grok_", "c7_", "leader_", "sentinel_", "mechanic_", "workbench_",
                "crew_room_ext_", "crew_room_", "planner_hq_ext_", "planner_hq_",
                "sentinel_watch_ext_", "sentinel_watch_", "mechanic_shop_ext_", "mechanic_shop_"), key=len, reverse=True):
        if stem.startswith(old):
            stem = stem[len(old):]
            break
    stem = stem.replace("metallicroughness", "mr").replace("_1", "").replace("basecolor", "basecolor")
    return "%s_%s.webp" % (model, stem)


def main():
    if os.path.isdir(OUT):
        for f in os.listdir(OUT):
            if f.endswith((".glb", ".webp")):
                os.remove(os.path.join(OUT, f))
    os.makedirs(OUT, exist_ok=True)
    seen = {}  # sha -> shipped texture name
    names = {
        "a33ec58a9b45f374082a8031bf5061e7": "host_atlas_basecolor.webp",
        "29b497d84b995ff9d395028886e46df3": "host_atlas_mr.webp",
        "7040484bae4947934e5de07f9aeb43e4": "building_trim_basecolor.webp",
    }
    for src, model in sorted(MODELS.items()):
        o = json.load(open(os.path.join(SRC, src)))
        g, binb = o["gltf"], base64.b64decode(o["bin64"])
        base = os.path.dirname(os.path.join(SRC, src))
        for img in g.get("images", []):
            data = open(os.path.join(base, img["uri"]), "rb").read()
            md5 = hashlib.md5(data).hexdigest()
            name = seen.get(md5) or names.get(md5) or tex_name(model, img["uri"])
            if md5 not in seen:
                seen[md5] = name
                with open(os.path.join(OUT, name), "wb") as f:
                    f.write(data)
            img["uri"] = name
        js = json.dumps(g, separators=(",", ":"), sort_keys=True).encode()
        js += b" " * ((4 - len(js) % 4) % 4)
        binb += b"\0" * ((4 - len(binb) % 4) % 4)
        glb = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(binb))
        glb += struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(binb), 0x004E4942) + binb
        with open(os.path.join(OUT, model + ".glb"), "wb") as f:
            f.write(glb)
        print("%-34s -> %s.glb (%d bytes)" % (src, model, len(glb)))
    print("textures:", len(seen))


if __name__ == "__main__":
    main()
