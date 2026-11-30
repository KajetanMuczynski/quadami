# 2026-11-30 · Claude (cloud thread) · The cover's lattice: even translations put every quarter-turn cone on one checkerboard class
- Repos/commits: exp/guide-ring-cycles (this commit: two check scripts, no solver change); baseline master 76a81ac.
  Follows `2026-11-30-results-budget-and-line-drops.md`.
- Asked (Kajetan): research the dropped lines as mathematics (code -> math); prepare questions for two UAM
  professors (optimisation, lattices). The questions and the formulation are in a private doc, not in the repo.
- No new remesh runs. Two checks on existing data, each with its prediction written first.

## The formulation (read from `solveQuadCover`, quadparameterizer.cpp, and `fixNextBatch`, mixedintegerleastsquares.cpp)
Unknowns: a uv point per corner and a translation per seam half-edge. Energy: per face edge, weight su*sv times
the squared difference between the uv edge and the frame's image of the 3D edge. Linear constraints: gauge
(corner 0 at the origin); per interior edge uv_c = R^r uv_c' + t_c, t_c = 0 off the seams; per regular vertex the
rotated translations around it sum to zero; a feature edge keeps one coordinate. Integers: every translation in
2Z, the kept coordinate of a feature edge in Z. After elimination 3,482-11,464 unknowns of which 233-476 are
integers (blade, 600-5,541 quads). With the reals eliminated too it is a closest-point problem on the lattice
sum(p_i Z) in the norm of a Schur complement. [I] That complement has not been computed.

## What the even translations force
A cone is the fixed point of the transitions around it, x = R x + T. For a quarter turn and T = (2a, 2b):
x = (a - b, a + b), so u + v is even. Mixed-Integer Quadrangulation (Bommes, Zimmer, Kobbelt 2009) asks only for
T in Z^2 and the cone in Z^2, which allows u + v odd as well. [I] So our lattice is a sublattice of the standard
one: each quarter-turn cone has half the positions, and one rounding step moves it along a diagonal or by two.
The even-translation rule came with upstream's native parameterizer (8c9f01f5, in v1.2.0).

Check 1, `tools/bench/cone_parity.py` on the one rounded dump we have (blade, 5,541 quads, private):

| cones | vertices | corners | integer | u + v even | odd |
|---|---|---|---|---|---|
| quarter turn (rotation sum 1 or 3) | 83 | 523 | 523 | 523 | 0 |
| half turn (rotation sum 2) | 9 | 60 | 60 | 22 | 38 |

- [C] The claim holds for every quarter-turn cone of that map. One map, one run: a consequence of the constraints,
  not a statistic.
- The pass line I wrote said "every cone". That was wrong and failed on the 9 half-turn cones: x = T / 2 there,
  any integer point. Split by rotation sum after seeing the result.

Check 2 (second route, other data and code), `tools/bench/quad_colours.py` on master's existing outputs
(d5239e1da7c7, 76a81ac): two-colour each part along its edges, count interior valence 3 and 5 vertices per colour.
Prediction: one colour in at least 95 % of parts.

| set | parts tested | one colour | valence 3/5 vertices | in the minority colour |
|---|---|---|---|---|
| primitives | 60 | 60 | 1,536 | 0 |
| cad | 144 | 108 | 2,496 | 201 (8 %) |
| corpus | 205 | 47 | 9,169 | 1,000 (11 %) |
| closed | 103 | 39 | 1,135 | 284 (25 %) |

- [M] Prediction failed on three of four sets. The outputs lean to one colour (an unrestricted mesh would be near
  an even split) but are not confined to it. Same picture for `fast` and `quality` runs.
- Not established: where the minority vertices come from. [I] Candidates: the finishing pass after extraction,
  extraction over folded map regions, islands solved by another path.
- [I] Nothing here shows that the sublattice causes folds or dropped lines. Supporting only: `cover_period=4`
  made all 24 blade runs fail, and one `cover_period=1` run had 229 rounded flips against 2,693 but an invalid map.

## Proposed test (not run; pass and fail to be fixed in a plan commit first)
`cover_lattice=points`: translations in Z, and both uv coordinates of one corner of every cone in Z (the standard
conditions). Pass: libQEx accepts the maps, and on the blade (24 runs, fallback off) folded faces fall below the
130 of the most careful rounding; then the bands, `cad`, the three real models. Fail: libQEx rejects, or folded
faces stay at 130 or above: the lattice is not the floor.

## What would falsify this
- A rounded dump with a quarter-turn cone at odd u + v.
- The standard lattice giving the same folds and row shifts as the even one.

## What I did not re-check
- More than one dump; cones on feature edges or on open boundaries (the blade has no boundary vertices).
- Whether the minority-colour vertices of check 2 are cones of the map or made later.
- No fresh worker on either check.
