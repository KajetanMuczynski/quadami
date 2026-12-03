# Preview before remeshing: design

Design note for a "see it before you run it" step in the Quadami panel (Kajetan's wish, 2026-10-28:
something like the Decimate modifier, which shows its result while the ratio is dragged). Thread
"Design preview before remeshing", 2026-10-31, master `57c19f9`. Kajetan agreed to the overlay
on 2026-10-31; §4.4 says what was built and how it measured against the gates. It overlaps with density paint (TODO 5.8,
[GUIDES-AND-DENSITY.md](GUIDES-AND-DENSITY.md) §2), the pre-run checks (G13: a `--plan-only` CLI
mode) and Finer / Coarser after a run (G17).

Labels: **[M]** measured here (§3, `tools/bench/preview_report.py` over `ab.py` runs, re-runnable),
**[C]** checked in code at `57c19f9`, **[I]** inferred, **[U]** unverified (memory or Blender API
details not tried).

## 0. Result

- **A cheaper run is not a preview of the run you keep.** A 1-ulp replicate of the final run (the
  noise floor: same settings, input moved by one float step) puts its poles where the final run
  has them with skill 0.97 (1 = same places, 0 = random; §3). Fast at the same Target Quads gets
  0.64 and a run at a fifth of the target 0.31; their size pattern explains 78 % and 59 % of the
  final run's variation, against 96 % for the replicate [M, corpus set; the sculpt set agrees].
  On the largest inputs the fifth-target run still costs 0.68-0.71 of the full run (cat 1.7M,
  nefertiti 2.0M triangles; 0.62 on the 10-island sword) [checked: 3 sequential runs each, tight],
  because input handling does not shrink with the target. So the low-count preview is rejected:
  it costs real time, shows a different mesh, and saves least where waiting hurts most.
- **The run already is the preview** [C]: the result is a new object, the source stays hidden, and
  Remesh on a result remeshes its source again and replaces the result (`addon/quadami/__init__.py`,
  `OBJECT_OT_remesh_quads.execute`). What the user lacks is (a) a sense of quad size *before* the
  first run and while dragging Target Quads, and (b) faster re-runs.
- **Recommendation: a density overlay** (§4.1). The core's own plan (`--plan-only`, which G13
  needs anyway) returns the planned quad edge length per input vertex and the planned count per
  island; the panel draws it as a colour overlay on the source with a legend in scene units and
  "about Q quads planned". Dragging Target Quads rescales it in Python (edge ∝ 1/√N), so the
  slider is instant like Decimate's; a new plan runs only when adaptivity, paint or the mesh
  change, or the target moves more than 2× from the planned one. Cost: everything before the
  isotropic remesher, **median 5-6 % of a Quality run at the same target** [M], but it is input
  handling, so it grows with the input, not the target: under 1 s up to 100k triangles, 2-5 s at
  0.24-0.57M, 13-16 s at 1.7-2.0M (55 % of nefertiti's run, 5.6 s of it the input fold check,
  which a plan can skip [I]). So on a heavy sculpt the first overlay takes seconds, and the
  overlay should come with the warm input cache (§4.2). It shows density only, never loops or
  poles, and says so.
- **Not recommended:** a flow preview (cross field and cones, 28 % of a run [M], misses the
  spiralling loops, which come from rounding later); an automatic re-run on every slider change
  (full runs, heat on a 4-core laptop). Fast stays a setting, but the user guide should stop
  calling it a preview (§4.3).
- Density paint needs this overlay anyway: painting without seeing the size it asks for is blind.
  Build order: G2a request → `--plan-only` + overlay (this note) → 5.8 paint, which then only adds
  a term to the planned size.

## 1. What the user decides with a preview

| Decision | Setting | What shows it | Today |
|---|---|---|---|
| How fine overall | Target Quads | quad size, total count | only after a run; G17 (planned) suggests Finer / Coarser from it |
| Where detail goes | Adaptivity, later density paint | size per region | only after a run |
| Will small or thin parts survive | Target Quads | lost-parts warning after the run | the core's far rule after the run; no input-only predictor works (research/target-guidance-2026-10-28.md: thickness correlates at about 0) |
| Edge flow, loops, poles | (none; guides later, 5.7) | the quads themselves | only after a run; spirals come from integer rounding (research/edge-loops-handoff-2026-10-28.md) |

Decimate can preview all of it because its result is cheap. For a field-guided remesher only the
first two rows can be shown without the run; the last two need the run itself [I, measured for
poles and loops in §3].

## 2. Options

| Option | Cost per update | Shows | Misses |
|---|---|---|---|
| A. Run at a lower target (and/or Fast) | 0.15-0.26 of a run (set medians), 0.68-0.71 on 1.7-2M-triangle inputs [M] | a mesh | its poles, loops and size pattern differ from the final run's (§3.1) |
| B. Full run as preview (today) | one run | everything | the wait: 2.5-20 s for 100k-1M-triangle sculpts at 3k-10k quads (research/speed-memory-2026-10-22.md) |
| C. Density overlay from the core's plan | median ~5-6 % of a run (<1 s to 16 s by input size) once, then free while dragging Target Quads [M for the prefix, I for the rescale] | planned quad size per region, planned count | loops, poles, lost parts, the realised count's retries |
| D. Flow overlay (cross field, cones) | ~28 % of a run (§3.2) [M] | field directions and cone positions | spirals (rounding), extraction failures, lost parts; cones also shift in singularity simplification [I] |
| E. Auto re-run on every change | one full run per slider release | everything, late | CPU and heat; cancelled runs waste up to a run each |
| F. Warm re-runs (cache the preprocessed input by hash) | saves the input preprocessing: 3-8 % median, 30-52 % on 1.6M+ inputs (speed-memory §1) | (makes B faster) | nothing; costs disk or resident memory |

## 3. Measurements

Runs: `ab.py run master` on the `corpus` set (18 meshes, targets 2,000 and 10,000, Fast and
Quality) and the `sculpt` set (7 tessellations of one creature, 2,000 / 5,000 / 15,000), plus
`--replicates 1` of the largest Quality target on both, `--jobs 4` on a 4-vCPU container, core
`395e0f46e4d2`. Analysis: `python tools/bench/preview_report.py $AR_WORK/runs/<key> --set corpus`
(and `--set sculpt`). Its metric code is separate from `metrics.py`. Aggregates over whole sets, so
no replicates are needed; the sculpt set is the second, independent set.

Metrics (per mesh, preview against the largest Quality run on the plain input):
- **Pole skill** = (recall − chance) / (1 − chance): recall is the share of the final run's poles
  (interior vertices of valence ≠ 4) that have a preview pole within 2h (or 4h), h the final run's
  mean edge, the same distance for every preview; chance is the same with as many random preview
  vertices. 1 = same places, 0 = no better than random.
- **Size r²**: share of the variance of log local edge length (per final-run vertex) that the
  preview's value at the nearest point explains, after scaling by √(preview quads / final quads).
- **Loops**: share of edge loops that close (Blender's Alt+click rule) and the longest loop's share
  of the vertices.

### 3.1 How well a cheaper run predicts the final one [M]

Medians over the meshes; time is the CLI time ratio preview / final.

| Set | Preview | Time | Pole skill 2h | Pole skill 4h | Poles (preview / final) | Size r² | Closed-loop share, abs. diff |
|---|---|---:|---:|---:|---:|---:|---:|
| corpus (final Quality 10k) | 1-ulp replicate (floor) | 0.93 | 0.97 | 1.00 | 1.00 | 0.96 | 0.02 |
| | Fast 10k | 0.51 | 0.64 | 0.78 | 0.81 | 0.78 | 0.07 |
| | Quality 2k | 0.26 | 0.31 | 0.62 | 0.65 | 0.59 | 0.11 |
| | Fast 2k | 0.16 | 0.24 | 0.41 | 0.59 | 0.25 | 0.08 |
| sculpt (final Quality 15k) | 1-ulp replicate (floor) | 0.94 | 0.92 | 0.95 | 1.00 | 0.98 | 0.03 |
| | Fast 15k | 0.48 | 0.72 | 0.82 | 0.93 | 0.94 | 0.05 |
| | Quality 5k | 0.35 | 0.70 | 0.86 | 0.91 | 0.91 | 0.07 |
| | Quality 2k | 0.20 | 0.41 | 0.64 | 0.81 | 0.79 | 0.20 |
| | Fast 2k | 0.15 | 0.32 | 0.44 | 0.71 | 0.67 | 0.19 |

- The final run is stable: a 1-ulp change keeps poles and sizes almost exactly. So the gap in the
  other rows is the preview's error, not noise.
- Fast at the same target moves about a third of the poles and drops 7-19 % of them; it is its own
  result, not a quicker copy of Quality.
- A run at a fifth of the target puts its poles worse than Fast at every distance (0.31 against
  0.64 at 2h, 0.62 against 0.78 at 4h, corpus), and its size pattern is the worst of the Quality
  rows; on single meshes r² falls below 0 (corpus minimum −0.70) [M]. A third of the target
  (sculpt 5k) does better (skill 0.70 / 0.86, r² 0.91) but costs 0.35 of a run.
- Closed-loop share: the final runs close 30 % (corpus median, range 0-64 %) and 52 % (sculpt) of
  their loops; previews miss that share by 5-20 points against a floor of 2-3.
- Time of Quality 2k against Quality 10k grows with input size: 0.14-0.30 up to 240k triangles in
  the set run. Single runs under `--jobs 4` are noisy (a replicate's time differs by 0.73-1.11×),
  so the large cases were re-timed sequentially, three runs each [checked]: cat (1.7M) 14.0 s
  against 20.7 s = 0.68, nefertiti (2.0M) 17.4 s against 24.4 s = 0.71, sword (45k triangles, 10
  islands) 4.4 s against 7.2 s = 0.62. Input size is not the only cause: many islands also keep
  the floor high.

Fast against Quality time, single runs without parallel load (koala, hand, demosthenes at 10k):
Quality takes 1.7×, 1.7× and 2.1× as long [M, one run each]; the set medians above (0.51, 0.48)
agree. The user guide and the Resolution tooltip say 1.5× (the 2026-10-15 figure, TODO 2.15);
§4.3 corrects it.

### 3.2 What a plan-only or flow preview would cost [M]

Share of a single-island run's time spent before each preview could stop (from `stages.jsonl` and
the report): plan-only = the whole run minus the isotropic remesher's own steps, the parameterize
and extract phases, retries, merge, the final surface projection and relax and the lost-parts
pass, i.e. input cleanup, fold check, split, contexts and decimation; flow = that plus the
isotropic remesh and everything up to and including "Simplifying singularities".

| Set | Run | n | Run time (median) | Plan-only share | Flow share |
|---|---|---:|---:|---:|---:|
| corpus | Quality 10k | 16 | 9.1 s | 0.05 (max 0.55) | 0.28 (max 0.67) |
| corpus | Quality 2k | 16 | 2.0 s | 0.17 (max 0.72) | 0.40 (max 0.75) |
| sculpt | Quality 15k | 5 | 16.3 s | 0.06 (max 0.27) | 0.28 (max 0.50) |
| sculpt | Quality 5k | 5 | 5.3 s | 0.24 (max 0.50) | 0.49 (max 0.61) |

The plan-only part is input handling, so in seconds it depends on the input, not the target
(Quality 10k / 15k): koala (99k triangles) 0.8 s, demosthenes (240k) 2.3 s, sculpt_voxel (449k)
4.2 s, sculpt_dyntopo (572k) 5.3 s, cat (1.7M) 12.6 s, nefertiti (2.0M) 15.9 s, of which the input
fold check is 5.6 s. The size the quads follow ("Computing scaling field") runs on T, after the
isotropic remesh, so a plan-only mode needs its own evaluation on the decimated mesh (§4.1). A
`--plan-only` mode would also skip writing and reading the output and add the transfer of sizes
to input vertices (not measured).

**Independent check** (a separate worker whose only task was to disprove these numbers, own code):
pole counts, loops' inputs, size r² (also with 8 neighbours: 0.97 / 0.98 floor, 0.84 / 0.95 Fast)
and the floor held. It found two errors in the first version of `preview_report.py`, both fixed
above: the pole tolerance scaled with the coarser mesh (which made the fifth-target run look as
good as Fast: 0.64 instead of 0.31), and the plan-only prefix left out input cleanup and the fold
check (max 32 % instead of 55 %).

### 4.1 Density overlay (recommended) [I, design]

**Core.** `--plan-only` (G13's mode) stops after the size field and writes, beside the report:
- per island: area, planned quads (with the small-island floor applied), whether the floor set it;
- per input vertex: the planned quad edge length h in scene units, as a raw `f4` array (the G2a
  request format; no OBJ round trip).

The size must be the one the quads follow, i.e. stage 5's per-face scale m_f (REFERENCE §3 row 5,
`parameterizer.cpp`), not stage 3's target edge h, which only sets T's resolution (M7: two
estimators). Today m_f is computed on T. The cheap route evaluates the same law on the decimated
mesh; whether that is close enough is gate P1 below. If not, the plan also builds T (the flow
prefix, ~28 %), which is still far below a run.

**Add-on.**
- Panel: a *Show Density* toggle under Target Quads. On: one plan in the worker (same subprocess,
  Esc cancels), then a viewport overlay on the source: colour by h relative to the mesh's median,
  legend "quad edge 1.2-4.8 mm", and the line "About 9,800 quads planned (10,000 asked; 3 small
  parts at their minimum)".
- While Target Quads is dragged: h·√(N₀/N) on every island not held at its floor, count
  Σ max(N·Aᵢ/A, floorᵢ); instant, no worker [I]. Re-plan on release when the target left
  [N₀/2, 2N₀] (decimation keeps about 8 triangles per planned quad, `decimateIfTooDense` in
  `autoremesher.cpp`, so the curvature estimate changes with N), or when adaptivity, paint or the evaluated mesh change; debounce 0.5 s, cancel a running
  plan when a newer one starts.
- Drawing: `gpu` draw handler (`SpaceView3D.draw_handler_add`) with a batch built from the
  decimated mesh the plan used (about 8 triangles per planned quad, so 80k for 10k quads, not the
  sculpt's millions) [U: cost not measured; offset or X-ray needed against z-fighting with the
  source]. No attribute is written to the user's mesh (no undo step, no file growth).
- Wording: "planned size". After a run, the report's realised count stays the authority (G17).

**Gates before it ships** (measured with `preview_report.py` extended by a plan column):
- **P1** planned h against the realised local edge length of the Quality run at the same target:
  size r² ≥ 0.8 on both sets (Fast's level on corpus is 0.78, the floor 0.96). Below that, build T
  in the plan; if still below, do not ship the overlay.
- **P2** planned count within ±10 % of the realised count in 90 % of the runs of all public sets
  (retries ×1.25 and extraction losses are not in the plan; G13's 584-run data says 45 runs came
  out above 1.1× the target).
- **P3** plan time ≤ 15 % of the run at the same target, median over the corpus, including the
  hand-over, and a re-plan on a cached input (§4.2) under 1 s for inputs up to 1M triangles.

### 4.2 Faster re-runs (complements the overlay)
- G2a raw arrays: the OBJ hand-over is 1.1 s / 5 s / 17 s at 0.33M / 1.3M / 5.2M triangles
  (GUIDES-AND-DENSITY §4.1) on top of the core.
- Warm input (option F): cache the cleaned, split and fold-checked input on disk keyed by the
  input's hash and the settings that affect it; a re-run of the same sculpt skips 30-52 % of its
  time on 1.6M+ inputs (speed-memory §1; 44-55 % on cat and nefertiti here), and a re-plan of the
  overlay becomes cheap. Disk, not a resident worker (a held 1M-triangle input is about 0.5 GB,
  speed-memory §1). Needs its own A/B (byte-identical output is the bar).
- G17 Finer / Coarser after a run: the realised result's detail, with numbers.

**Built 2026-11-18 (warm input cache, `feat/warm-input-cache`).** `--input-cache <file>`
(`RemeshRequest::inputCachePath`, interface 1.16) keeps the input after cleanup, orientation, fold survey
or repair and island split, plus the raw mesh (the report compares the output with it), keyed in the file
by the worker's build id, the mesh and the fold settings. The add-on names one file per mesh and worker in
its extension user folder (4 newest, at most 1.5 GB) and writes no OBJ on a hit; a file the worker cannot
use is removed and the run starts again with the mesh. Decimation is not cached (it depends on the
target). A plan has no fold survey; the first run from its file adds it and rewrites the file.

- Output: `ab.py lane` light (790 public runs and 44 private, u0 + u1, byte-identical), and the same 834
  runs with `--head-cli-arg=--input-cache={input_cache}` (302 wrote the file, 532 read it) byte-identical
  to the base without a cache [M].
- Time, CLI only, 10k quads, 2 sequential repeats on the cloud container (the add-on also skips its OBJ
  write, 0.4 s at 0.4M and 1.2 s at 1.1M triangles) [M]:

  | input | run, no cache → hit | plan, no cache → hit | file |
  |---|---|---|---|
  | tentacle 0.39M tris | 12.0 → 5.9 s (−51 %) | 5.1 → 4.5 s (−11 %) | 24 MB |
  | happy 1.09M tris | 32.2 → 28.0 s (−13 %) | 11.4 → 8.5 s (−25 %) | 65 MB |
  | private head 0.14M tris | 6.8 → 6.4 s (noise) | 5.4 → 5.4 s | 8 MB |

- Reading [I]: the gain is the fold survey (5.6 s of tentacle's run; a plan skips it anyway) plus the
  cleanup and split, so it is far below the 44-55 % this section estimated from whole-run shares, and
  nothing below about 0.2M triangles. The survey's cost on tentacle is a first-run problem too; making it
  cheaper would help every run, cached or not.

### 4.3 Small wording fix (in this PR)
User guide, Advanced > Resolution: Quality takes about twice as long as Fast (§3.1), and Fast is
not a preview of the Quality result (a third of the poles move). New text: "Fast to try settings
quickly; a Quality run at the same Target Quads has about the same quad size, but its poles and
edge loops differ." The Resolution tooltip in the add-on says "about twice as long".

### 4.4 Built: plan-only core and the overlay (2026-10-31)

*Superseded in part by §4.5 (2026-11-04): the plan now comes from the continuous cover solve, and the
overlay follows Target Quads within ±20 %. The numbers below are those of the first plan (the size law on the decimated mesh).*

Thread "Build density preview overlay", branch `feat/density-overlay`. Kajetan's ask: a swipe check
around a typed Target Quads (for example 4k-6k around 5k) that shows which details keep their quads,
fast enough to drag; plan once, rescale on every move.

**What it does** [C]
- Core `planRemesh()` / CLI `--plan-only`: input handling and the island split as in a run, then each
  island is decimated (as `resample` does before the isotropic remesher) and the Parameterizer's own
  size law (`plannedFaceEdgeLengths`, the m_f of stage 5 on the decimated mesh) gives a planned quad
  edge per face. Log edge is smoothed over the vertex graph (32 Jacobi steps, keeps the count) and
  moved to the input vertices by nearest decimated vertex. Output: `plan.bin` (float32 edge per
  input vertex, then uint32 island), the report's `plan` block (area share, planned and floor quads,
  left-out per island). The fold survey is skipped unless Repair Folds is on. A normal run takes the
  same code path as before (`parameterize()` calls the same refactored functions; lane below).
- Add-on: **Preview Density** under the main settings runs the plan in the worker (progress bar,
  Esc cancels). The result stays in memory: the plan, the source's positions and triangles and one
  GPU batch with three numbers per vertex (a = edge·√q₀, area share, floor). The shader computes
  edge(N) = a / √max(N·share, floor), so moving **Change** (−50 % to +100 %, it sets Target Quads)
  or Target Quads itself is one uniform and a redraw; nothing in Python or the worker runs. Colour:
  orange smaller, blue larger than the plan's median, two octaves; an optional checker about one
  planned quad across. The overlay is pushed a quarter of a quad edge towards the eye, so it shows
  over the source and over a result lying on it.
- Cache and invalidation: one preview, in memory, for the object it was made on. Dropped when that
  object's geometry changes (depsgraph `is_updated_geometry`: edit mode, modifiers) and on file load.
  Hidden with "preview again" when a planning setting differs (Adaptivity, Sharp Edge, Resolution,
  Edge Scaling, Smooth Normal, Follow Marks), when Target Quads leaves ½×-2× of the planned count,
  or when the object is gone. Remesh does not use the plan; no disk cache was built (P3 below).

**Measured** (`tools/bench/plan_report.py` over `ab.py` runs: plans with `--cli-arg=--plan-only`
at 2.5k, 3.5k, 4.2k, 5k, 6k, 7.1k, 10k against Quality runs at the same targets; corpus 18 meshes,
sculpt 7; one replicate, set aggregates; independent re-check: see "what I did not re-check")

| | corpus | sculpt | gate |
|---|---|---|---|
| P2 run quads / planned quads, median (in ±10 %), at N/N₀ = ¼ to 4 | 0.994-1.000 (94-100 %) | 0.992-0.994 (100 %) | ±10 % in 90 %: **pass** |
| P1 r² per quad, fresh plan (median over mesh × target) | 0.54 | 0.77 | ≥ 0.8: **fail** |
| P1 r² of 16-quad regions | 0.60 | 0.79 | |
| \|log₂ run / plan\| per quad, area-weighted mean (weighted median) | 0.19 (0.16) | 0.19 (0.15) | |
| region size error at 5k, median over meshes (worst) | 0.14 log₂ (0.33) | 0.14 (0.23) | |
| **swipe**: region size change between two runs vs the plan's change, 5k→6k (planned −0.13) | 0.053 (worst 0.18) | 0.052 (0.07) | |
| same, 2.5k→5k (planned −0.50) | 0.086 (0.29) | 0.077 (0.10) | |
| rescaled plan vs fresh plan at 2× / ½×, median | 0 on 11 meshes (no decimation); 0.08 where non-zero, max 0.14 | 0.055, max 0.12 | |
| P3 plan / run time, median (max); plan seconds max | 0.061 (0.68); 9.7 s | 0.26 (0.63); 3.2 s | ≤ 0.15: **corpus pass, sculpt fail** |

Two rows are weaker evidence than they look (found by the independent check): the planned count is
1.000-1.024 × N on corpus, so "the run lands on Target Quads" scores the same on P2 (the plan adds
only the small-part floors, which matter on sculpt_parts); and on one part the rescale is one factor
everywhere, so a plan-free uniform change gives the same swipe error to three decimals. The swipe
rows show that runs follow the √ law region by region, not that the plan's pattern is right; that is
P1. sculpt_degenerate and sculpt_steps give byte-identical runs, so the sculpt set has 6 independent
meshes (medians move by under 0.01).

Per mesh (fresh plan, regions r²): hand 0.85, spot 0.83, human 0.78, koala 0.72, plane 0.71, cat
0.68, sculpts 0.68-0.85; poor: nefertiti 0.17, thin_leaf 0.44, spot_noisy 0.25, wingnut −0.07,
csg_bracket −0.04, sword −0.50. Two failure kinds [M]: on sword, nefertiti, hammer and wingnut the
plan has the right order but about twice the run's contrast (slope of run on plan 0.3-0.6; sword's
plan spans 4× where the run spans 1.8×); on csg_bracket, spot_noisy and thin_leaf the plan is nearly
flat (std 0.04-0.09 log₂) while the run varies 0.2-0.3, which no smooth size law predicts. No global
gain fixes both (slopes 0.3-3 across meshes). The earlier T route (plan on the isotropic mesh,
smoothed) reached region r² 0.69 on corpus [M, 5k only] at a higher cost (it builds T), so P1's
fallback "build T" does not pass either.

Plan time grows with the input, not the target [M]: under 0.5 s up to 100k triangles, 1-3 s at
0.13-0.57M, 8-9 s on cat and nefertiti (1.7-2.0M, half a run). It is a one-off per mesh and
settings; swipes never re-plan.

**Reading** [I]
- While dragging, the overlay is right about the change: the edge goes as 1/√N on each part, and
  runs follow that region by region within about 4 %. That is a property of the remesher, not of the
  plan. What the plan adds is the pattern (which parts get smaller quads) and the absolute size, and
  those are the weak part: a region is about 10 % off on average, 25-30 % on the poor meshes. So the
  overlay answers "which parts get more or fewer quads, and roughly how big", not "this ridge gets
  exactly 3 quads".
- His ±20 % band was too narrow to see: ±20 % quads is only −9 % / +12 % edge, smaller than the
  plan's own error, so the bar spans ½×-2× (−29 % / +41 % edge); the rescale stays exact or within
  14 % of a fresh plan there. Against the runs the band is lopsided [M, 1 replicate]: a plan made
  at half the count and rescaled up fits the run better than a fresh plan on 10 of 12 decimated
  meshes (cat r² 0.74 against 0.65), one made at double the count worse (demosthenes 0.57 to 0.34).
  The plan's mesh (about 18 triangles per quad) is finer than the run's T (4.5); see the lead below.
  Beyond it the panel asks for a new preview instead of drawing a
  stale one.
- P3 fails on 0.4-2M sculpts (a quarter to half a run; a re-plan of a 1.7-2M input takes 8-10 s
  where the gate asked under 1 s). The warm input cache (§4.2) would cut that,
  but swipes don't need it; build it with G2a only if waiting for a re-plan bothers in use.
- Gate P1 failed; by this note's own rule the overlay would be dropped. Kajetan decides (thread
  card, 2026-10-31); recommended: ship it labelled "planned", with the accuracy in the tooltip and
  user guide.

**What would falsify this**
- Replicates flipping the half-count advantage above on most meshes.
- A part with a spatially varying planned change (paint, several parts at their floors) where the
  plan's change beats the uniform one; until then the swipe rows say nothing about the plan.
- On his laptop, a swipe that visibly lags on a 1M+ sculpt (the batch is the full source mesh;
  only tried with software GL here, 99k triangles drawn and read back in 0.05-0.25 s).
- A sculpt where the regions the overlay shows as finer come out coarser (sign flip, not only
  contrast). Seen only on csg_bracket (slope −0.1 to −2), whose plan is nearly flat, so it shows
  almost one colour there; every organic mesh and sculpt had a positive slope.

Independent check [checked]: a fresh worker with its own metric code (quad size as mean edge
length or √area; plan read at the nearest point on the input triangles, at the four corners or at
the centre's nearest vertex; regions as balls of two quad edges) got per-quad r² 0.525-0.539 corpus
and 0.759-0.766 sculpt, regions 0.60 / 0.78, best linear fit 0.63-0.64 / 0.77-0.78. It confirmed
that `plan.bin` follows the input's vertex order (shuffled input, same plan permuted), that plans
and the corpus runs are byte-identical on re-run with the current build, and the time ratios.

**What I did not re-check**
- Replicates: one per run (aggregates only; no claim here is about one mesh's discrete result).
- The private sculpts and the `external`, `brush`, `usage` sets (accuracy; the lane covered bytes).
- The overlay on real Blender 4.2 and 5.2 with a GPU: drawing was checked in pip `bpy` 5.2.3 with
  software EGL (image looked right); the CI smoke runs in background mode without drawing.
- Timings ran with `ab.py --jobs 3` on both sides, not alone.

### 4.5 Plan from the continuous cover; ±20 % bar (2026-11-04)

Thread "Narrow density overlay prediction bar". Kajetan's ask: the ±20 % bar of §4.4, which needs the
plan's absolute region size to be right (his call of 2026-10-31: P1 must pass first).

**Why P1 failed** [M, stage diagnostics, one run each]: the cover solve realises only part of the size
field it is asked for. Its own `continuous_size_slope` (realised log edge against requested, per face
of T) is 0.43 on sword and 0.77 on spot; rounding and untangling change it by under 0.02. Any size law,
on the decimated mesh or on T, predicts what the cover is asked for, not what it gives: hence the
plan's doubled contrast on sword and nefertiti, and the flat plan on CAD and noisy parts.

**What changed** [C]: `planRemesh()` runs each island as a run does up to the first (continuous) solve
of the cover (`QuadParameterizer::parameterize(..., planFaceEdges)`; the rounding, untangling and
extraction are skipped) and takes per face of T the edge of a unit cell of that map,
√(3D area / uv area). 8 Jacobi steps of log smoothing on T (was 32 on the decimated mesh), the count
kept, nearest-vertex transfer as before. If the cover fails on an island, that island falls back to
the size law. The overlay follows Target Quads within ±20 % and asks for a new preview outside it;
Anisotropy is now a planning setting.

**Measured** (`tools/bench/plan_report.py`, new columns `rerr` = median |log₂ run / plan| of 16-quad
regions with the bias left in, `rp90` its 90th percentile; ab.py Quality runs at 2.5k/5k/10k, fresh
plans, medians over mesh × target; core tree 4e709af32016 with the prototype, one replicate unless noted)

| | first plan (§4.4) region r² / rerr / rp90 | continuous-cover plan |
|---|---|---|
| corpus (18) | 0.63 / 0.16 / 0.41 | 0.96 / 0.04 / 0.13 |
| corpus, runs u1-u5 at 5k (5 replicates) | 0.62-0.67 / 0.155-0.166 | 0.94-0.96 / 0.043-0.049 |
| sculpt (7) | 0.78 / 0.17 / 0.56 | 0.96 / 0.04 / 0.11 (5k: 0.99) |
| plan at 5k against runs at 4.2k / 6k (the band's ends) | corpus 0.16, sculpt 0.18 | corpus 0.064, sculpt 0.058 |
| two runs of the same mesh (u0 against u1-u5 at 5k, the noise floor) | | corpus 0.022, sculpt 0.051 |
| plan time / run time at the same target, median (max) | 0.07 (0.64) | corpus 0.62 (0.75), sculpt 0.72 (0.76); 19.5 s max (2M triangles) |

Per mesh (fresh plan, region r² / area-weighted rerr): every corpus mesh improved; worst after:
csg_bracket 0.40 / 0.20 (was −0.04 / 0.19: the pattern is better, the size on its flat faces still
about 15 % off), sword 0.79 / 0.09, spot_x8 0.89 / 0.07, spot_noisy and wingnut 0.91. Smoothing
steps (corpus fresh r² / rerr): 0: 0.95 / 0.05, 4: 0.96 / 0.04, 8: 0.96 / 0.04, 16: 0.94 / 0.05,
32: 0.89 / 0.07. Rejected: the requested size after the curl correction (0.74 / 0.11 at 0.50 of a run)
and the cover on Fast's T against Quality runs (0.70 / 0.12 at 0.33). The private sculpts give the same
picture (only metrics here); his sword's small flat parts stay 10-35 % off.

Independent check [checked]: a fresh worker with its own metric code (sizes sampled on the input
surface, a ball of three local edges as the region) found the continuous-cover plan at r² 0.89-0.92,
error 0.05-0.06 (first plan 0.32-0.47 / 0.14-0.15; uniform size 0.245), r² 0.82-0.88 over the five
replicates, and no leak from the run into the plan. So the numbers above depend on the region
definition by about 0.05 in r²; the conclusion does not.

Second independent check [checked] (another fresh worker, balls of 2.5 local quads on surface samples,
bias kept): the ±20 % band holds (plan at 5k against runs at 4.2k / 6k: corpus 0.058, sculpt 0.052; at
5k 0.037 / 0.038; a uniform plan 0.22 / 0.37-0.40), and the first plan was far worse on the private
sculpts (head 0.37-0.50, cube 0.10-0.13, sword 0.12-0.20). It found the weak spots below, which the
set medians hide:
- csg_bracket is worse than a uniform plan at every target (0.22-0.28 against 0.14-0.18; the plan's
  size on the flat faces about 16 % too small); spot_noisy is no better than uniform away from the
  planned count; cloth_sheet is 0.03 at the planned count but 0.18 at the band's ends.
- Private head: 0.02 against the plain run, but its 1-ulp replicates at 3k come out 0.10 off
  (r² 0.3-0.5), 0.04-0.05 at 6k: at low counts two runs of the head differ more than the plan does
  from either, so the plan cannot be closer than that.
- Private sword: small flat parts (the flowers) come out 11-28 % larger than planned, growing with the
  target, in every replicate (worse than uniform at 6k and 10k); the blade drifts by 3-12 %.

**Reading** [I]
- The plan's region error is now about one third of the band's half-width (±20 % quads = −9/+12 %
  edge = 0.13-0.16 log₂), so the ±20 % bar shows real differences; ±30 % would too.
- The cost is the gate P3 failure: about half a run (Kajetan accepted it, 2026-11-04). A plan runs once
  per mesh and settings; swipes inside the band redraw only. Reusing the plan's solve when Remesh runs
  at the planned count is the follow-up that makes the plan not wasted work.
- P1 as written (r² ≥ 0.8) passes on both sets; the absolute region error is the better gate for the
  bar, and it sits close to the noise floor on organic meshes and sculpts. Flat CAD faces and small flat
  parts are the exception (above): there the overlay is a rough guide only, which the tooltip and user
  guide say.

**What would falsify this**
- A replicate set where the plan's region error rises well above the band's half-width on organic meshes.
- A geodesic region definition (the checks used Euclidean balls, which can cross thin parts) giving much
  lower r².
- On his laptop, plan time far above half a run.

**What I did not re-check**
- The `external`, `brush`, `usage`, `cad` sets; Fast-resolution plans against Fast runs.
- Plans made at other targets and rescaled beyond the band (only 2× and ½×, about 0.08 log₂ from fresh).
- Timings ran with `ab.py --jobs 3` on both sides.

### 4.6 Low-poly input: fitted transfer (2026-11-05)

Thread "Fix density bar on coarse meshes", after the third independent check (research note
density-bar-disprover-2026-11-04): on CAD inputs the overlay was 1.7-3.4x too small, worse than a
uniform guess, because each input vertex took the nearest vertex of T and a box's only vertices are
its corners, where the run makes its smallest quads.

**What changed** [C]: where an input triangle is wider than T's mean edge, `transferPlannedEdges()`
samples the plan at the centres of k × k equal sub-triangles (k = longest side / T's mean edge, at
most 32) and sets the vertices of such triangles to the least-squares fit of the overlay's linear
interpolation to those samples (other vertices held at their nearest T vertex as before), clamped to
the range of their samples, then scales the fitted vertices so the interpolation keeps the samples'
quad count. A cone's fan keeps its gradient to the tip; a box face shows its average. Core only:
`plan.bin`, the report and the add-on are unchanged. A first variant (area mean of 1/edge² per vertex)
was rejected: it flattens the cone's gradient (open cone 0.05 → 0.41).

**Measured** (ab.py Quality, `cad` also Fast; plans at T and runs at 0.8T / T / 1.2T, u0-u5 on both
sides; median over cases of the per-case median |log₂ run / plan| of ~16-quad regions with the bias
kept; metric B splits each input triangle so that sub-triangles are at most half a quad and reads the
plan as the shader interpolates it, metric A is the third check's own code on input triangles)

| | before | fitted | uniform size |
|---|---|---|---|
| cad + primitives + usage (40 meshes × targets × res = 80 cases), at T, B | 0.380 | 0.182 | 0.246 |
| same, at 0.8T / 1.2T, B | 0.408 / 0.374 | 0.167 / 0.208 | 0.234 / 0.254 |
| same, at T, A | 0.554 | 0.099 | 0.192 |
| corpus + external + thin (44 meshes, u0, at T: an aggregate), B / A | 0.041 / 0.040 | 0.038 / 0.040 | 0.245 |
| plan time (sequential, nemetona, cad_cylinder) | | +3-8 % | |

Per mesh [M, B at T]: cad_box q4000 1.83 → 0.46 (uniform 0.46), wedge 1.88 → 0.47, cube q5000
1.92 → 0.50, cone 1.06 → 0.34, cylinder 0.90 → 0.33, csg_bracket_rot 0.20 → 0.09 (corpus csg_bracket
0.145 → 0.082), open cone 0.05 → 0.13 at 1k (the only case worse than before; 0.26 → 0.18 at 5k).
Organic meshes: no case worse than before by more than 0.02.

**Reading** [I]
- The 2-3x error is gone. Most of the gain is the overall size (the old overlay was about 2x too small
  everywhere); with the scale factored out, cad is old 0.220 / fitted 0.213 / uniform 0.209 (check
  below). Set medians beat uniform; single meshes (wedge, box, a 64-segment cylinder, an L-shape) stay
  0.01-0.03 worse than uniform. On a box, wedge or cube it is about uniform: the run's quads still shrink toward corners and rims by about 1.4x inside
  each face (B 0.46 at 4k), and eight corner values cannot draw that. Showing it needs a finer display
  mesh (the plan sampled inside big faces and drawn on a subdivided copy), which changes `plan.bin` and
  the add-on; not built. The user guide says big faces show their average.
- The ±20 % bar remains meaningful on organic meshes; on low-poly hard surface it is a guide to the
  average per face only.

Independent check [checked] (fresh worker, own metric: each run quad's √area against the shader's
edge at the closest input point, plus cubic regions of ~16 quads; research note
density-coarse-disprover-2026-11-05): survives. Low-poly sets old / fitted / uniform 0.366 / 0.175 /
0.222; organic 0.039 / 0.039 / 0.233, no run worse by more than 0.005; five new low-poly meshes
(thin box, L-shape, 8×6 torus, plate with peg, star) 0.898 / 0.164 / 0.191, fitted better than old in
90 of 90 runs. Its qualification is in the reading below.

**What would falsify this**
- A low-poly mesh (not in cad, primitives, usage) where the fitted overlay is worse than uniform in B.
- A separate metric (e.g. geodesic regions or per-quad sizes against the shader's per-pixel edge) giving
  the fitted plan no gain over before on cad.

**What I did not re-check**
- Fast plans on primitives and usage; Follow Marks or Adaptivity ≠ default; the add-on in Blender
  (unchanged code, same arrays).

### 4.7 Change bar removed (2026-11-23)

Kajetan's hand test of the 0.3 build: the **Change** bar wrote Target Quads behind the user's back, and
Blender filled it from 0 to +20 %, so every negative value looked like no change. The bar is gone; the
overlay follows Target Quads inside the same ±20 % band (it already did when the count was typed), and
the panel names that range. One number, which the preview never writes, so Remesh uses what the panel
shows. A separate trial count with an Apply button was rejected: two counts that can disagree, and
Remesh would run the one the user is not looking at.

Not changed here (0.4 candidates): within ±20 % the overlay barely moves (+13 % quads is about −6 %
edge, about 4 % of the colour ramp, and the checker steps by 19 % in edge), and it replaces the
model's own shading.

### 4.8 Remesh goes on from the preview; the plan's quad lines over the shading (2026-11-27)

Kajetan's 0.4 asks (plan-0.4 §5): a preview that shows a change of Target Quads, keeps the model
readable, is not planned again on every press, and that Remesh reuses.

**Plan reuse, chosen design.** The preview is now a real run that plans itself once every island is
decimated (`RemeshCallbacks::planReady`, interface 1.18; CLI `--plan-output`, `--plan-report-json`,
`--wait-after-plan`) and then waits. Remesh with the same object, mesh content (positions, triangles,
marks and guides), worker and every run parameter tells it to go on (`continue` on stdin); anything else
stops it. The plan is the one `planRemesh()` makes (same code, called between the decimation loop and
the parameterize loop on the calling thread, so no TBB task blocks), and the run continues from the
state it would have had anyway, so its mesh is the plain run's to the bit by construction (checked: head
10k, 5 runs; `tests/plan_ready_test.cpp`; the add-on's `CliTest.test_wait_after_plan`). The run's
progress is mapped so the plan lands at 50 %; the wait counts in no time of the report.
Rejected: a disk cache of the solver state after the continuous cover (a second file format inside the
solver to keep in step with it; the rounding builds and factors its system again anyway); a worker
process kept alive between separate runs (same state, but a new protocol and lifetime for every stage).
Not done: reusing the plan's own cover solve in the run (the plan solves each island once more, about
the parameterize stage's cost). It needs the parameterizer split into a continuous and an integer phase
held across all islands; that is the remaining ~40 % of a Remesh after a preview.

Measured [M, CLI on master + this branch, cloud, 4 cores, one job at a time, median of 5 runs; every
continued run's OBJ identical to the plain run's]:

| Mesh | Triangles | Target | Plain Remesh | Preview (to the wait) | Remesh after preview |
|---|---|---|---|---|---|
| Head (private) | 138,876 | 10k | 8.97 s | 6.39 s | 5.64 s (−37 %) |
| Lion statue (public) | 63,338 | 5k | 3.07 s | 2.05 s | 2.00 s (−35 %) |
| Happy Buddha (test-only) | 1,087,716 | 10k | 42.2 s | 15.1 s | 28.4 s (−33 %), one run, *unconfirmed* |

The preview (to the wait) costs about what `--plan-only` did (it adds the report's fold survey).

**Plans kept.** Hide only stops drawing; the last four plans stay in memory, keyed on object, mesh
content, plan settings and worker, so showing one again, or an undo after an edit, needs no plan. A mesh
edit hides the preview; a Remesh hides it too (the result is what to look at). Only one run ever waits;
it is stopped by another preview, a file load, a Remesh of anything else, or 15 minutes unused.

**Overlay.** Drawn over Blender's shading (alpha blend, no depth write). Grid: the integer lines of u
and v of the plan's continuous cover (the map the run rounds into its quads, before the rounding), drawn
on the isotropic mesh T it was solved on, which the worker hands over with the plan
(`--plan-cover-output`: T's positions and triangles, a uv per corner, the island per triangle). One uv
unit is one quad at the planned count, so at Target Quads N each island's map is scaled by
sqrt(max(N share, floor) / q0) in the vertex shader: the lines run along the quads' directions, one
planned quad apart, and follow the count smoothly. Lines closer than about 3 px fade out. Tint (off by
default) is the old orange/blue on the input mesh, faint; left-out parts are grey. The panel adds what
Remesh will do ("goes on from the preview" or "runs from the start", and why), that exact loops and poles
appear after Remesh, and, with guides, about how many quads go around each guide loop (length over the
planned edge along it).

Round 1 drew an object-space cubic lattice instead (step = planned edge rounded to quarter octaves). It
was rejected in review (2026-11-27, "the lines don't align, it looks bugged"): the lattice ignores the
quads' directions, so its lines cut across the surface at arbitrary angles, break where the step changes
and turn into contours on curved sides.

Limit of the cover grid: the charts of neighbouring triangles differ by a quarter turn and a translation
that the continuous solve has not yet made an integer (the rounding does that), so lines jump along the
cover's seams, and cones show as points where 3 or 5 lines meet but can still move in the rounding.
The jumps were rejected in review too (2026-12-02: "some lines straight up don't align"); §4.9 removes
them for the drawing.

### 4.9 Seam-snapped lines (2026-12-02)

Cause [M]: on Spot at 3,000 quads the cover has 1,754 seam corners; the translation across a seam is a
median 0.35 quads off a whole number (max 0.5), so the integer lines on its two sides miss each other by
up to half a quad (the back of the head and the rump in his screenshots).

Fix, add-on only (`addon/quadami/cover_seams.py`; the core and the run are untouched): at the shown
scale k each seam's translation t goes to round(k t) / k, and the change is spread over the map as a
smooth offset d per uv vertex, least squares of `sum |d_i - d_j|^2` over chart edges plus
`10 sum |d_b - R d_a - (round(k t)/k - t)|^2` over seam corners, by Jacobi-preconditioned conjugate
gradients in numpy (Blender has no scipy). The system is linear and block-diagonal per island, so the
drawn map is `k (uv - G(t)) + G(round(k t))`: the first term is solved once, the second only when a
seam's rounding changes, and between those the shader scales the map as before (one more vec2 per
corner). Covers up to 12,000 uv vertices solve inside the draw; bigger ones 0.15 s after the count
stops moving, keeping the previous snap meanwhile.

Measured [M] (Spot, plan-only, one run each, k = 0.92, 1.0, 1.08): median jump per seam corner, before
→ after: 3,000 quads (13k-triangle cover) 0.33-0.36 → 0.005-0.006; 10,000 (41k) 0.32-0.36 → 0.006;
30,000 (124k) 0.32-0.36 → 0.006-0.008 quads. 95th percentile after 0.07-0.10, 0.04, 0.03. Solve
time: one-off 0.05 / 0.24 / 0.9 s (map base and first snap), each rounding change after it 0.01-0.03 /
0.04-0.10 / 0.09-0.54 s. Screenshots (Blender 4.0.2 under Xvfb, same plan, raw vs snapped):
`preview-0.4-round3/` in the shared folder.

What is left [M, I]: the residual sits at cones (a 3- or 5-valent point moves to the snapped charts'
fixed point, which is fine to draw) and at a few seam branch points where the rounded translations do not
add up to zero; the least squares bends the lines there by up to a third of a quad instead of breaking
them. The lines are still the continuous map: the run's own rounding can put loops and poles elsewhere.

## 5. Design critique (what may have been missed)

- **The Decimate analogy breaks at the loops.** Decimate's preview *is* its result. Ours can only
  be the result if it is a full run; anything cheaper shows another mesh, and users judge edge
  flow from whatever mesh they see. A preview that looks like quads invites exactly the wrong
  judgement, which is why the overlay draws colour, not quads.
- **The weak spot is not visible in any preview.** Spiralling loops (Kajetan's 2026-10-28 test)
  come from rounding; only guides (5.7) or a zero-shift constraint fix them. The overlay helps
  choose Target Quads and paint, not loops.
- **Lost parts.** It is tempting to colour "thinner than a quad" red. The keep-parts research found
  thickness useless as a predictor, so a risk map would give false calm on some parts and false
  alarms on others; it stays out until a gate shows it works.
- **Paint shows the request, not the result.** A density step forces poles that today's field does
  not place, so painted regions may come out short of the asked ratio (GUIDES-AND-DENSITY §2.3).
  The overlay must say "planned", and the 5.8 report must show realised against requested.
- **Heat.** A plan on every slider tick would keep his laptop's cores busy; hence the Python
  rescale while dragging and plans only on release.
- **Is the overlay good enough?** For choosing Target Quads it competes with G17's Finer / Coarser,
  which needs one run but gives real numbers. If gate P1 fails, G17 plus warm re-runs is the
  better spend. The overlay's unique value is before the first run on a heavy sculpt and for paint.
- **Commercial tools.** As far as I know neither ZRemesher nor Quad Remesher previews before the
  run; both rely on fast runs and undo [U]. Instant Meshes shows its field interactively, but its
  whole run is near-interactive, unlike ours.

## What would falsify this

- Gate P1 failing on both routes (decimated mesh and T): then no cheap density preview exists and
  §4.1 is dropped.
- Users who, given the overlay, still remesh 2-3 times to pick Target Quads (then G17 is the tool).
- A low-count run whose pole skill and size r² reach the replicate floor on another set (for
  example the private sculpts) would revive option A for those meshes.
- Timings on Kajetan's laptop where the plan-only prefix is far above 6 % (the cloud and his laptop
  agreed within 1 % on one run in speed-memory §1).

## What I did not re-check

- The plan-only route itself: no code exists, so its accuracy (P1, P2) and its real cost with the
  size transfer are not measured; the prefix shares in §3.2 are an estimate from the full runs.
- The loop columns were not part of the independent check.
- Blender drawing cost and z-fighting of a `gpu` overlay [U].
- Private sculpts (head, sword) and the external sets; the second route was the generated sculpt
  set only.
- Times in the set tables ran with `--jobs 4` (shared cores): set medians are comparable, single
  runs are not (only cat, nefertiti, sword and three Fast/Quality pairs were re-timed alone).
- One replicate (u1) as the floor; enough for set aggregates, not for any single mesh.
