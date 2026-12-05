# Fleet World: handoff spec

This branch describes **Fleet World** completely enough that an implementer who has never seen it can build it end to end inside `heavy-duty/crew`. Fleet World is a 3D, game-like view of a crew fleet: every agent box is a droid that lives and works in a building on a small alien planet.

It holds two things:

1. **A spec** (`spec/`): the requirements, as MUST / SHOULD / MAY, with exact numbers, timings, colours and rules.
2. **A working prototype** (`reference/`): the page, assets and build scripts the spec was written from. It runs on placeholder data. Use it to see and measure behaviour. **Don't port it.** It grew as a chain of text patches over a single HTML file (`reference/fleet/build.sh`), and the spec, not the patch chain, is the source of truth.

Parent issue: [heavy-duty/crew#932](https://github.com/heavy-duty/crew/issues/932) (Fleet World concept). Where this branch and the issue disagree, the branch is newer: doc 09 lists what it supersedes. The main change is that droids are now **role-based**, not vendor-based.

**Product-owner decisions (2026-12-05).** Every open question is decided; doc 09 §11 has the table. The ones that shape the product most:

- **Fleet World is the new floor.** It replaces the floor's 2D Call and Cell desktop views and is served as the floor's main page. The phone view stays as its own simple app.
- One repository per fleet; fixed 10 seats; **one role per member**.
- Training ends when the box is hired, and the droid then waits as LOGIN NEEDED.
- Discharge deletes the member's box and everything belonging to it (`crew box rm`). Demolish deletes the fleet. Host buildings can be demolished too, in reverse build order.
- Every Needs you item can be dismissed (a real reject verb).
- The world layout lives on the host, and every operator login may edit it, journalled.
- Assets ship in the installer. **There is no standalone demo build**: the demo lives inside the app ("Load demo host").
- Fleets on other hosts are not drawn.

**This branch is self-contained.** Every runtime asset the prototype uses is included: droid and building models, textures, room exports, the layout JSON and the build-script inputs. Nothing outside the branch is needed to rebuild Fleet World. The multi-GB raw sources the droids were generated from are not included. They are not needed, and doc 08 describes how they were made in case you ever want to regenerate them.

### Live prototypes (artifacts)

The accepted prototypes are also published as claude.ai artifacts:

| Artifact | Link | Reference copy |
|---|---|---|
| Fleet World, the full prototype | https://claude.ai/artifact/M2KWCnPNrAGxpvn4oiezNv | `reference/fleet/` |
| Building Gallery: every building × construct / open / close / demolish / status | https://claude.ai/artifact/ASnCYFCzXsuoPnsnqmTVcq | `reference/buildings/` |
| Droid Clip Gallery: every droid × every animation clip | https://claude.ai/artifact/1rLiXnHcgT6RJteWEM44WG | `reference/gallery/` |

The artifacts are private to their owner, so an implementer may not be able to open them. The reference copies in this branch are the same pages and are enough on their own.

## Read in this order

| # | File | What it covers |
|---|---|---|
| 01 | [spec/01-overview.md](spec/01-overview.md) | What Fleet World is, the vocabulary, the main loops, the design principles |
| 02 | [spec/02-world.md](spec/02-world.md) | Planet and biome, camera and controls, start screen and demo, world builder, locked building view, minimap, HUD, loader and cache, the selected-droid video-call portrait |
| 03 | [spec/03-buildings.md](spec/03-buildings.md) | Each building type, its exterior and interior summary, status (closed / open / operating), every animation (construct, demolish, open, close, status), the `bldanim.js` contract, training, unlocks |
| 04 | [spec/04-droids.md](spec/04-droids.md) | Every droid role and vendor model, paint, rigs, animation clips, behaviour per state, navigation, portraits |
| 05 | [spec/05-rooms.md](spec/05-rooms.md) | Interiors: the crew station standard, the v6 crew building layout, host building interiors, nav data, lessons learned |
| 06 | [spec/06-data-model.md](spec/06-data-model.md) | World JSON schema, migrations, building and droid state machines, events, placeholder versus live data |
| 07 | [spec/07-performance.md](spec/07-performance.md) | Budgets, techniques that matter, measured numbers, pitfalls, the stress test |
| 08 | [spec/08-asset-pipeline.md](spec/08-asset-pipeline.md) | How every model, texture, room and building was produced, and how to regenerate it |
| 09 | [spec/09-crew-integration.md](spec/09-crew-integration.md) | Mapping every world concept to crew's real data and actions; delivery as the floor's main page in `crew floor`; the Call/Cell parity checklist; the decisions of 2026-12-05 |
| 10 | [spec/10-implementation-plan.md](spec/10-implementation-plan.md) | Ordered milestones (including M10, retiring the Call and Cell), acceptance criteria, tests, visual QA, risks, decisions, definition of done |

## The reference prototype

```
reference/
  fleet/       the Fleet World page
    index.html   the built prototype (open it over HTTP; it fetches m/)
    orig.html    the starting point, before any patch
    patch*.py    the evolution, in build.sh order (see fleet/PATCHES.md)
    build.sh     orig.html + patches -> index.html, then mktest.py and node --check
    bldanim.js   building animations and status visuals as pure functions of time
                 (generated from index.html on each build)
    m/           droid and building assets: glTF-in-JSON plus webp textures
  buildings/   the Building Gallery: every building x every animation and status
  gallery/     the Droid Clip Gallery: every droid x every animation clip
  room/        Blender (bpy) build scripts for rooms and buildings, their PNG/JSON
               inputs, the v6 layout (out6/layout.json), and the exported room
               and building assets (ship6/ is the v6 crew building, shipH/ the
               host buildings)
  pipeline/    asset-generation scripts, if the droids doc needed them
screens/       visual targets: screenshots of the accepted prototype
```

To run it locally:

```sh
cd fleet-world/reference/fleet && python3 -m http.server 8773
# open http://127.0.0.1:8773/  (the buildings and gallery folders work the same way)
```

`reference/fleet/index.html` loads three.js **r146** (core, GLTFLoader, SkeletonUtils, meshopt decoder) and Google Fonts (Chakra Petch, IBM Plex Mono, IBM Plex Sans) from CDNs. Every other asset is local. The crew `fleet-floor` page is dependency-free with no network; doc 09 covers how to reconcile the two.

## Visual targets

`screens/` holds screenshots of the state the product owner accepted. A clean rebuild SHOULD match them in composition, colour and readability, though not pixel for pixel:

| File | Shows |
|---|---|
| `world-home-view.jpg`, `world-thumbnail.jpg` | The demo world from the home view |
| `world-flow-sheet.jpg` | Start screen, world, hover, a locked crew building, host buildings, a dead sentinel |
| `locked-building-view.jpg`, `locked-view-fade.jpg` | The locked single-building view and its fade |
| `building-status-closeups.jpg`, `building-status-home.jpg` | Closed / open / operating, up close and from the home view |
| `closed-plates.jpg`, `sentinel-dish-and-closed-plate.jpg` | Status details |
| `anim-construct.jpg`, `anim-demolish.jpg` | Construction and demolition |
| `building-gallery-board.jpg` | The Building Gallery board |
| `host-training.jpg` | Training a host droid into an empty host building |
| `portrait-video-call.jpg` | The selected-droid video-call tile, every role and state |
| `planet-seeds-and-flora.jpg`, `planet-scatter-closeups.jpg` | The dust biome at three seeds, plus flora and rock close-ups |
| `stress-test.jpg` | A stress-test run |

## Ground rules for the implementer

- The spec wins over the prototype. Where they disagree, or the spec marks something as a known flaw, follow the spec and note it.
- Follow the repo's own process: `AGENTS.md` → `.ceremony/`, then `CONTRIBUTING.md`. Doc 10 maps the work onto it.
- Visual work is accepted only after a critical, multi-angle screenshot review. Every review pass lists the flaws that remain, and nothing is called done while known flaws are unlisted. Doc 10 describes the protocol.
