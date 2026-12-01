# 2026-12-01 · Claude (cloud thread) · RESULTS: part B, the T-mesh of the map before rounding
- Plan and lines: `2026-12-01-plan-part-b-tmesh.md` with its addendum. Asked (Kajetan): "good, start it then".
- Code: `src/AutoRemesher/tmesh.{h,cpp}`, hook and `exactCoverCopy` in `quadparameterizer.cpp`
  (`--experiment tmesh=1`, `tmesh_dump=<prefix>`), `tests/tmesh_test.cpp`, `tools/bench/tmesh_summary.py`.
  Commits acc4bd35, 0c53f6ca and the comment fix after the review. Labels: [M] measured, [C] checked, [I] inferred.

## Verdict by the plan's lines
| Set | Runs | Cover solves | Traced | Contract not met | Contract met, not traced | B1 | B2 | B3 | B5 | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| Blade (`axe`), part A substitutes + retarget | 24 | 24 | 20 | 4 | 0 | 0 of 6,184 cells | 0 | 0 | 0 of 24 differ | PASS |
| `primitives`, default + retarget | 204 | 204 | 204 | 0 | 0 | 0 of 14,450 | 0 | 0 | 0 of 204 | PASS |
| `closed`, default + retarget | 468 | 468 | 422 | 46 | 0 | 0 of 14,864 | 0 | 0 | 0 of 468 | PASS |
All plain + 5 replicates [M]. No fix-and-rerun round was used: the first run of each set is the one reported.
Part B PASSES. Rule 5 (blade): 4 of 24 runs do not meet the contract, under the quarter.
- B4 is 0 everywhere but is NOT a test: held and border edges are made arcs by construction [C, found by the
  reviewer]. What stands behind it is measured: 0 held edges and 0 border edges off the map's lines in these sets.
- Second route, added after the first blade result (stricter, not in the plan): the cells' width x height summed
  against the map's triangle area. Largest relative difference: blade 9.0e-15 (20 solves), primitives 2.4e-15
  (204), closed 5.7e-16 (422) [M].
- B5 for primitives was first compared across two builds (switch on at acc4bd35, off at 0c53f6ca), then again
  on one build: identical both times.

## The three models (not in the pass line, run once, as planned) [M]
6 runs, 288 cover solves: 226 traced, 59 contract not met, 3 not traced although the contract is met.
- 19 of the 226 traced solves fail B1, with 24 of 7,215 cells. All 24 lie next to a border edge that is not on
  a map line (23 such edges). This is the case the 2015 paper leaves open (Lyon et al. 2019 treats it).
- The 3 untraced: a vertex with two separate fans on pCylinder1 (the tracer refuses it). A limit of the tracer.
- B2 and B3: 0. Area: up to 2.6 % missing, in the solves with the non-rectangular cells.

## What was built, and where it departs from the plan's wording
1. Exactness without a tolerance. The map is copied to whole numbers through the solver's own elimination: the
   kernel values go on a grid of 2^-20 and every uv is rebuilt from them with the elimination's coefficients
   (all found to be binary fractions), so every constraint holds exactly; one step is 4.8e-7 cells. Then a path
   is a whole-number line, two paths meet at a whole-number point, and arrival order is a comparison of whole
   numbers. This replaces the cleaning of QEx (which needs whole-number shifts) and made Mandad and Campen 2019
   unnecessary for part B. All 896 solves whose winding met the contract got an exact copy (reason 8: 0 times) [M].
2. Vertices that are not start points are moved one step onto odd coordinates, start points and held lines stay
   even: no path can pass through a vertex or along an edge by coincidence. The traced map is therefore the
   exact copy, not the float map; the reviewer measured path pieces up to 20 steps (1e-5 cells) off the float
   isolines on the blade.
3. Order of events: a queue keyed by the LATER arrival at each meeting point, so a decision never depends on a
   path that is stopped afterwards. Our own design (no paper read specifies it).
4. Departures from the plan's wording, none touching a line: every end, corner and crossing of held lines is a
   start point, also on a line that has a cone (the plan said only lines without a cone); a mesh edge that lies
   exactly on a map line between two start points is taken as an edge from the outset (0 cases in all runs).
5. Simultaneous arrival at a right angle: give way to the right. 0 cases in the blade and public sets, 3 on the
   models; exercised by the test (11-12 per block shape). Head-on: 2 cases in `closed`, up to 30 in the test.

## What the T-mesh looks like [M]
- Blade, per traced solve (median): 85 cones, 122 start points, 357 paths, 310 cells; longest path 13 cells
  (most 32); 4 ms to trace. Picture sent to Kajetan (workspace only).
- Added start points were needed and worked: 108 solves in `primitives` (closed held rings on cones and
  cylinders, addendum 1) and 136 in `closed` (tori and two ellipsoid solves without cones). So the case no paper
  proves (a region without cones ends as four-cornered cells) held in every one of these [M].

## Independent review (fresh worker, task: disprove) [its measurements]
- With its own code on the line dump of 11 re-runs (8 primitives, blade at 3 targets): path starts = ends =
  paths; 0 crossings; every end on a line; the surface minus the lines falls into exactly `tmesh_cells`
  regions, each a rectangle when unfolded in the FLOAT map. Two negative controls fired.
- Weakened: B4 (above); the header's description of the area check (corrected); the area check was missing for
  primitives at that moment (since run, above).
- Not checked by it: `closed`, B5, replicates beyond u0, genus 1 or more.

## What would falsify this
- A solve with the contract met and a non-zero B1, B2 or B3, or an area difference above 1e-9, in these sets.
- A dump in which two paths cross, or a path ends on nothing.

## What I did not re-check
- No independent check on `closed`, so none on a traced torus (133 torus solves rest on B1-B3 and the area
  check alone).
- Whether the 50 solves with the contract not met would trace; whether `cornerConstraints` lists every marked line.
- The handedness of the right-of-way rule against the 2008 paper's figure (any fixed handedness is valid there).
- Nothing here says quantization helps. Part B only makes the structure parts C and D need.

## Consequences [I]
- Part C can start: per path its arcs in order are kept (`TMeshReport::traceArcs`, `arcLength`).
- Part A is now the measured limit of the pipeline: 50 of 696 solves in the pass-line sets and 59 of 288 on the
  models do not meet the contract.
- Borders off the map's lines are a real but small gap (24 cells on the models).
