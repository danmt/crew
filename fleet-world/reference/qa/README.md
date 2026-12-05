# QA scripts (prototype)

Headless Playwright scripts used to check the prototype. Install `playwright` (or `playwright-core` with a headless Chromium), serve the page, then run them.

- `stress.cjs <port> <out.png> <secs>`: runs the world with every building full and polls the page's `#dbg` readout. It stops at a simulated 240 s or more and reports three metrics:
  - the worst gap ratio between droids;
  - "bay steps", meaning droids entering another droid's cubicle;
  - 3-second stalls.

  The pass thresholds are in `spec/07-performance.md`.
- `tq2.cjs <out.png> <hash>`: screenshots a building in the Building Gallery (`reference/buildings`, served on 8775).

Headless Chromium uses SwiftShader (`--use-angle=swiftshader --enable-unsafe-swiftshader`). It runs at about 1–2 fps, so frame timings measured this way are only good for comparing runs, not as absolute numbers.
