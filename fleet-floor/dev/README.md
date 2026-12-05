# fleet-floor/dev — the world's vendoring tools (#932)

Nothing here is served or built into a page. These tools turn the accepted
Fleet World prototype's models into what `fleet-floor/assets/` ships; run them
only when the art changes, then `fleet-floor/build.sh` (which rewrites
`assets/manifest.json` and the pages' asset list) and commit the result.

| tool | what |
| --- | --- |
| `world/vendor-assets.py` | the prototype's models and textures → `assets/`, renamed by role and building (`builder.glb`, `planner_hq.glb`, …), shared textures given one neutral name. Deterministic |
| `world/demesh.cjs` | decodes each model's `EXT_meshopt_compression` buffers into plain bytes, so the page needs no WASM decoder: the world's CSP compiles no WebAssembly (`server/floor/WORLD_API.md`, decision 12; `src/world/DECISIONS.md` 32). Needs `meshoptimizer@0.18` (`npm i --no-save`); deterministic |

```sh
python3 fleet-floor/dev/world/vendor-assets.py <prototype dir>
npm i --no-save meshoptimizer@0.18
for f in fleet-floor/assets/*.glb; do node fleet-floor/dev/world/demesh.cjs "$f" "$f"; done
fleet-floor/build.sh
```

three.js itself is vendored by hand in `fleet-floor/vendor/three/` (r146, the
files the prototype loaded), pinned by `SHA256SUMS`, which `build.sh` checks;
upgrading it is its own PR.

The 2D floor's whiteboard, its seed and GIF tools and its prototypes were
retired with the 2D renderer (#932). The world's own looks are checked in the
browser: `test/world.js` and the visual review at 1600 × 1000 (`?demo=1` for
the demo host).
