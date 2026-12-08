# 2026-12-08 · worker · track acute-filter: the quarter-turn arm fails on the fixtures

- Branch `exp/acute-filter`, cut from `exp/guide-ring-cycles` at `bcce921d`. Plan, rule and lines:
  `docs/research/tracks/acute-filter.md`, pushed at `dc4645e0` before any code of the arm. Lane R, fixtures only,
  one replicate: every number here is **unconfirmed** until the whole sets.
- Code: `--experiment acute_filter=quarter` (rule acute-filter-1, `quarterAcuteSectors` in
  `src/AutoRemesher/quadparameterizer.cpp`, record `acute_sectors`) and `--experiment acute_filter=off` (control
  arm K). Script: `tools/bench/acute_filter_runs.py` (re-makes the fixtures' inputs, runs the CLI per arm into a
  fixture-shaped run folder, prints the table). Outputs: project files `acute-filter/`.
- Papers: keyword search of six held PDFs (plan, section 0). No rule found for a feature sector that rounds to 0
  quarter turns.

## Verdict
**Arm Q failed** (line L1). It keeps no more hard length on the fixtures: acute-dropped length summed over the
fixtures is 95.00 mean-edge units before and after (L1 needed 47.50 or less). L2 and L3 pass (below). The filter
itself is confirmed by intervention: switched off, 5 of the 6 `closed` fixtures lose their T-mesh.

## Measured [M] (12 fixtures, `acute_filter_runs.py`, `tmesh_runs.py`, `tmesh_slice.py`, `numbers_mesh.py` of
`exp/numbers-are-a-mesh`, `lines_followed.py`)
- Switch unset: 12 of 12 traced `tgeom` equal to the fixtures'; `out.obj` byte-identical and every stage record
  equal (times, memory and input path aside) to a build of `bcce921d`, 12 of 12.
- Acute sectors the rule sees, of 24 on 5 `closed` solves (none on `primitives`): under 15 deg 8, one face only (no
  inner edge) 14, turned 2 (both on ellipsoid 0.003 t150 u2), already a quarter 0, no allowed edge 0. On u2 the
  two turned sectors leave the dropped length unchanged (19.4 % of hard length): other apexes' reach still covers
  those edges.

| line | A0 | Q | K (report only) |
|---|---:|---:|---:|
| L1 acute-dropped hard length, summed (mean-edge units) | 95.00 | 95.00 (fails) | 0 |
| L2 solves with a traced T-mesh | 12 | 12 | 7 |
| L2 stuck in Z / T1 / T2 failing | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 of 7 |
| L2 Z1 holds | 11 | 12 | 7 of 7 |
| L2 extractor gives the quantizer's quad count | 11 (torus u5: QEx abort) | 11 (same) | 7 of 7 |
| L2 numbers describe a mesh (`numbers_mesh.py`) | 11 | 11 | 7 of 7 |
| L3 folded quads in the slice, summed | 36 | 37 (limit 44.6) | 17 (on 7 solves) |

- Q changed one solve (u2): quads 238 -> 242, folded 7 -> 8, held quad edges 44 -> 42, held length lost in Z
  0.0056 -> 0 (so Z1 holds there now), N disagreements 10 -> 16 (`lines_followed.py`).
- K, the filter off: on every `closed` fixture where A0 drops acute length (5 of 5) the continuous map gets
  degenerate triangles (1 to 11) and miswound regular vertices (1 to 6), so the T-mesh is not traced (reason 7,
  winding contract); on the one with no acute drop (u1) nothing changes. `primitives` unchanged.

## Checked [C]
- The loss is real, by a second route: K's constrained share minus A0's equals A0's acute share on 4 of 5
  (u2 19.0 vs 19.4 points, t500 6.0 vs 6.0, torus fast 1.8 vs 1.8; ellipsoid 0.03 17.2 vs 19.7, the rest is the
  misaligned share moving). Torus u5's hard length differs in K (113 vs 298), so it is not comparable.
- The filter's stated reason (same isoline family pinches the sector): its removal gives degenerate map
  triangles on exactly the solves with acute drops (record) and the code comment's TODO 2.5 count is not re-checked.

## Inferred [I]
- On these fixtures the dropped length is at sectors the rule cannot reach: slivers under 15 deg and sectors of
  one triangle (two hard edges on one face). Those need the mesh changed (split the face, or move the hard edge),
  not the rounding. The `closed` hard edges are rims the remesher makes sharp on noise, not marked lines.
- On the blade, the acute filter is the only thing that drops marked-line length (numbers kept private, project
  files `private/acute-filter/`). Whether those sectors are slivers, single faces or turnable is not known: the
  blade's input mesh is not in the pack, so Q cannot be run on it.

## What would falsify this
- The whole sets or the blade showing Q's L1 passing (sectors there turnable and not covered by other apexes).
- A fixture run where K keeps the T-mesh on a solve with acute drops.

## What I did not re-check
- Whole sets, replicates, the blade. The `ci/output_gate.py` meshes with the switch unset (fixtures only; the
  unset path only adds a null pointer argument). The angle and face count of the blade's acute sectors.

## Addendum, same day: the blade (run by this worker at the coordinator's request)
- The blade's exact input (hash equal to the pack's runs) was run with the pack's flags, 24 runs per arm; with the
  switch unset the traced records equal the pack's, 24 of 24. Numbers are private (project files
  `private/acute-filter/`, never in the repo).
- Verdict: **arm Q fails on the blade too**, by line L2. Unlike the fixtures, the blade's acute corners are almost all
  turnable, and Q passes L1 there, but turned sectors leave the continuous map with miswound and short cones [M],
  so the T-mesh is not traced on most runs. Why the map does not realise the moved cone is [I], not checked by a
  second route.
