# 01: Overview

## What Fleet World is

Fleet World is an operator's view of a `heavy-duty/crew` fleet, presented as a small, living sci-fi settlement on an alien planet.

- **Each box is a droid.** Every agent box (a member of a room) appears as a droid whose model is chosen by its **role** alone (triage, builder, reviewer; planner, sentinel, mechanic). The vendor behind the box (claude, codex, grok, kimi…) has **no visual effect**. Its behaviour (working at its bench, wandering, asleep in its pod, collapsed) shows its live state.
- **Each room is a building.** Every crew room is a **crew building**. The host's three "chairs" (planner, sentinel, mechanic) each get a **host building**, staffed by a single droid.
- **The settlement is the fleet's shape.** You see at a glance which rooms exist, which are staffed enough to run, which are working right now and which need you, without reading a table.
- **The world is also a builder.** The operator places buildings, waits for them to be constructed, trains (hires) droids into them, and demolishes them (discharging their members first). In the real product these map to crew actions (see doc 09): training is `crew hire` and is done once the box is hired; discharge deletes the member's box and everything belonging to it; demolish deletes the fleet.
- **The world is the floor.** In crew, Fleet World replaces the floor's 2D Call and Cell desktop views and is served as the floor's main page. Phones get their own simple app (decided 2026-12-05; doc 09 §7).
- **The HUD carries the operator's work.** Panels for *Needs you*, *Rooms*, *Activity*, *Host* capacity and *Commands* frame the world, and clicking any droid opens its card with a live **video-call** portrait.

Fleet World is a view over crew, not a game with its own economy. Everything it shows MUST come from the fleet's real state in LIVE mode, or from a clearly labelled demo dataset in demo mode.

## Vocabulary

| Term | Meaning |
|---|---|
| **World** | The planet plus every building placed on it. Persisted per operator or host (doc 06). |
| **Biome** | The planet's look: ground palette, scatter kinds, sky and fog. There is one biome today ("dust"); a fixed set, chosen by the admin at server bootstrap, comes later. |
| **Seed** | A per-world integer that drives scatter placement, craters and mottling. Same seed, same planet. |
| **Crew building** | The building for one crew room. The v6 layout: 10 member slots on a 0.90 m bench, a loop corridor, sleep pods. |
| **Host buildings** | **Planner HQ**, **Sentinel watch** and **Mechanic shop**. Each holds at most one droid of its role. |
| **Droid** | One box or member, rendered as a rigged, animated model. |
| **Role** | Crew roles: builder, reviewer, triage. Host roles: planner, sentinel, mechanic. **The role selects the droid's model, paint and behaviour.** |
| **Vendor** | The engine behind a box (claude, codex, grok, kimi…). It does **not** affect the droid: there is no vendor-specific model, paint or behaviour. At most it is a text detail on the card. Some prototype asset files still carry legacy vendor names (`m/triage.json` was `grok.json`, builder paint started as `codex`); doc 04 maps them to roles, and the implementation SHOULD rename them. |
| **Droid state** | working · idle · asleep · held (stopped or paused by the operator or scheduler) · silent (no signal, "dead") · training. |
| **Building status** | **closed** (understaffed) · **open** (staffed, nobody working) · **operating** (at least one droid working). |
| **Construction / demolition** | Animated lifecycle phases of a building, each with a progress bar. |
| **Training** | Hiring a droid into a building, shown with a progress bar like construction. |
| **Locked view** | Clicking a building fades into a view of that building alone, roof lifted, with nothing else rendered. |
| **Home view** | The default camera framing the whole settlement. Key `0`. |
| **Portrait / video-call tile** | The live, face-on picture of the selected droid in its card, styled as a video call, not CCTV. |

## The main loops

```
 ┌──────────── first visit ────────────┐
 │ loader (all assets, GPU warm-up)    │
 │   → start screen                    │
 │      ├─ Load demo host              │
 │      └─ Build your own (empty)      │
 └─────────────────┬───────────────────┘
                   ▼
           ┌───────────────┐   hover: highlight + tooltip
           │  WORLD (home) │── click building ──▶ LOCKED BUILDING VIEW
           │  view         │◀─ Esc / World / 0 / minimap ─┘   (droids, cards, portrait)
           └───────┬───────┘
                   │ builder panel
                   ▼
   place building (ghost, ≥1 m gap) → CONSTRUCTION (progress bar)
       → built: closed (no staff) → TRAIN droids → open → operating
       → DEMOLISH: discharge members → demolition animation → gone
```

**Unlock order.** An empty world starts with only **Planner HQ** available. The **Sentinel watch** unlocks once Planner HQ is built, then the **Mechanic shop**. Crew buildings unlock after that, any number, anywhere.

## Design principles

These come from the product owner's reviews. Hold to them.

1. **Readable from the home view.** Status, identity and trouble MUST read at the default zoom. Labels, sign colours, the minimap and silhouettes carry it; fine detail is a bonus for close-ups.
2. **Contrast matters.** Droids MUST stand out from floors and ground. Palettes are chosen for value contrast, not just hue.
3. **Real buildings, worn sci-fi.** Buildings have massing, more than one level, personality and wear (grime, cracks, chips, streaks), never plain boxes.
4. **Alive but calm.** Ambient motion is subtle: swaying flora, gentle pulses, a webcam bob. Motion means something. Operating looks different from open; a silent droid lies still.
5. **No hitches.** Interactions MUST NOT stall the frame. The rules that achieve this are in doc 07: no shader recompiles, preloading, the locked view, a fixed light pool.
6. **One building at a time.** Opening a building locks you into it, and the rest of the world is not rendered.
7. **The user's world is the user's.** User-built worlds allow buildings as close as 1 m apart. Only the demo is spaced generously (about 13 m) to look clear.
8. **Critical visual review.** Every visual change is reviewed from several angles and close up, and the remaining flaws are listed. Nothing is "done" while known flaws are unlisted.

## Scope

**In scope**
- Everything in docs 02–08, wired to crew's real data and actions (doc 09).
- Retiring the floor's 2D Call and Cell desktop views, with a parity checklist and redirects (doc 09 §7, doc 10 M10).
- A Building Gallery and a Droid Clip Gallery as developer and QA pages, if the repo's conventions allow (doc 10).

**Out of scope for now**
- More than one biome, and the biome picker at bootstrap. The data model MUST be ready for them (doc 02, doc 06).
- Live multiplayer editing of a world. (Several operators share one host's world, and every operator login may edit it, one save at a time with an etag and a journal; doc 09 §6.)
- Fleets on other hosts (multi-host is a separate epic).
- A standalone demo build. The demo lives inside the app ("Load demo host").
- Sound.
