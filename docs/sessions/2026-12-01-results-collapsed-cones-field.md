# 2026-12-01 · Claude (cloud thread) · RESULT of the one run: at the collapsed cones the field asks for ordinary cones
- Repos/commits: exp/guide-ring-cycles c2062f30 (`winding_dump`), build 26dcb380d4c9. Plan:
  `2026-12-01-plan-collapsed-cones-field.md`, committed before the run.
- One run as planned: blade, 5,541 quads, plain input, fold fallback off. It reproduces the known run (52 flips in
  the continuous map, 2,693 after rounding, 61 folded faces): the worst of the 24 baseline runs.

## Against the plan
| | prediction | result |
|---|---|---|
| P1 | every collapsed quarter-turn cone is asked for an ordinary angle | PASS: 15 of 15 (12 asked 2.5 pi and given 0.5 pi, 3 asked 1.5 pi and given -0.5 pi) |
| P2 | at least 7 of the 9 half-turn cones are asked for 3 pi | FAIL: 2 are (both given pi); 7 are asked for pi by the field itself, 6 of them get it |
| P3 | the wrongly wound cones are those two groups only | 18 = 15 quarter-turn + 2 asked 3 pi + 1 asked pi and given -pi |
Verdict by the plan: pass on the quarter-turn cones (the fault is in the map), with one cone of the "mixed" kind.
My reading of the half-turn cones from the saved dump was wrong.

## Cones of the continuous map (93)
| field asks | map gives | cones |
|---|---|---|
| 2.5 pi | 2.5 pi | 31 |
| 2.5 pi | 0.5 pi | 12 |
| 1.5 pi | 1.5 pi | 38 |
| 1.5 pi | -0.5 pi | 3 |
| pi | pi | 6 |
| pi | -pi | 1 |
| 3 pi | pi | 2 |
- [M, one run] Where a quarter-turn cone collapses the cross field asks for a normal valence-3 or valence-5 vertex;
  the least-squares map delivers one turn less. 12 of 43 cones asked for 2.5 pi collapse, 3 of 41 asked for 1.5 pi.
- [M, one run] 7 of 93 cones are asked by the field for an angle of pi, a valence-2 vertex. That is upstream of the
  map: no repair of the map makes those ordinary.
- [M, one run] 31 regular vertices are wound wrongly (28 folded to an angle of 0, 3 to -2 pi).

## The same vertices after rounding and after the untangler (not judged by the plan)
| | after rounding | after the untangler |
|---|---|---|
| the 18 collapsed cones | 16 still wrong, 1 right, 1 degenerate | 13 wrong, 4 right, 1 degenerate |
| the 75 healthy cones | 37 wrong | 32 wrong |
| regular vertices wound wrongly (31 before) | 1,719 | 1,689 |
- [M, one run, the worst one] Rounding does far more damage here than the continuous solve: half of the healthy
  cones lose their winding, and the untangler, working with the integers fixed, recovers 5 of 37.

## What would falsify this
- Other inputs, targets or models where collapsed cones are asked for unusual angles.
- A dump of a `cover_lattice=cones` run in which the healthy cones still lose their winding at rounding.

## What I did not re-check
- More than this one run; where the seven valence-2 requests come from (feature corners, the simplifier).
- No fresh worker.

## Read today for the same question (the parts that bear on it, not every page)
- Feature-Aligned Parametrization in Penner Coordinates (2025, from Kajetan): the current complete pipeline is a
  seamless map, sanitising, a T-mesh, greedy Bi-MDF quantization, a per-patch start and an optimisation, then QEx.
  It states that for the feature-aligned problem no conditions are known that guarantee a solution, shows a feature
  configuration with none, and relaxes some feature constraints when it must.
- Robust Field-aligned Global Parametrization (2014, from Kajetan): failures are of three kinds (the mesh's
  connectivity, the convexified constraints, the field's topology); its answer is a traced partition that refines
  the mesh, with layout changes on about 30 % of its meshes.
- Direct Seamless Parametrization (from Kajetan): rounds in batches by a growing threshold (all at once fails on
  hard models, one by one is too slow) and picks floor or ceiling by laying out a small patch both ways.
- Not read: Integer-Grid Maps (2013); the zip Kajetan sent is that paper's data, not its text.
