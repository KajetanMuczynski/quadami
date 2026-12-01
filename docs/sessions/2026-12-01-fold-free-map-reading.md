# 2026-12-01 · Claude (cloud thread) · Reading only: what replaces rounding, and where the continuous map folds

> Correction, 2026-12-01 evening: "read in full" below is wrong for Quantized Global Parametrization (2015), the 2021 T-mesh quantization paper, the 2019 prescribed-cones paper and the 2024 Penner paper. They were read through a web fetch that returns a small model's summary. The 2015 paper was read from its PDF later the same day; see `2026-12-01-qgp-read-and-noise.md`.

- Repos/commits: exp/guide-ring-cycles, this commit (`tools/bench/cone_collapse.py`; no solver change, no remesh runs).
  Follows `2026-12-01-results-cover-lattice.md`.
- Asked (Kajetan): no testing, pen and paper. Read the quantization papers in full; then research the fold-free
  continuous map ("piece 1") the most; say where exactly the search goes.

## Read in full
Quantized Global Parametrization (Campen, Bommes, Kobbelt 2015); Quad Layouts via Constrained T-Mesh Quantization
(Lyon, Campen, Kobbelt 2021); Reliable Feature-Line Driven Quad-Remeshing (QuadWild; Pietroni et al. 2021, PDF from
Kajetan); Seamless Parametrization with Arbitrarily Prescribed Cones (Campen et al. 2019); Seamless Parametrization
in Penner Coordinates (Capouellez, Zorin 2024). Abstract only: Bi-MDF (2023), Robust Field-aligned Global
Parametrization (2014). Not reachable from here: Integer-Grid Maps (2013), Feature-Aligned Parametrization in Penner
Coordinates (2025), Direct Seamless Parametrization.

## What replacing the rounding takes (from the two quantization papers)
1. A continuous seamless map without folds (both papers assume it). 2. A T-mesh traced on it (motorcycle graph).
3. The quantization (2015: greedy, minimum-weight cycles by a Dijkstra search, validity by a graph search, no
external solver; 2021: an integer linear program in Gurobi). 4. A final solve with the integer offsets between
singularities fixed and triangles kept positive (2015: IPOPT, re-linearised, no convergence guarantee).
- [I] Piece 4 is close to what the solver does with `cover_lattice=cones`: the quantization hands back integer
  offsets between singularities, which are that variant's integers. Not checked.
- QuadWild has no global map at all: features are patch borders by construction, paths are traced over mesh edges,
  one integer per patch side with parity as the only hard constraint, patches filled by patterns. No proof; 0.5 %
  of Thingi10K failed. Its figure 2 shows a mixed-integer parametrization folding where the patch method does not.

## Piece 1 in the literature
- Constraints are not reliable: the 2024 paper quotes the 2014 benchmark, IGM failing on about 25 % and MIQ with
  convexified constraints on about 17 %. The 2019 paper: barrier and constraint methods need a valid start,
  convexified constraints cut feasible instances away, and a mesh may admit no piecewise linear solution unrefined.
- Constructions with guarantees (2019) or with a perfect record on 16,000 meshes (2024) take prescribed cones, closed
  surfaces, no feature alignment, no boundary. No licence stated.
- Our own untangler (Garanzha et al. 2021, re-implemented) is of the class that needs no valid start.

## Piece 1 in our code
- `solveQuadCover`: the energy has no term against inversion and nothing stiffens it; no "stiffen" anywhere in src/.
- `untangleCover` runs once, after rounding, on two vertex rings around inverted faces with every integer fixed, and
  keeps its result only if fewer faces are bad. It never sees the continuous map.
- `SingularitySimplifier` only cancels opposite cones within 6 hops.

## Piece 1 in the existing records (no new runs; first `cover_result` of each run, no-switch arms of today)
| set | runs | continuous flips | next to a wrongly wound vertex | cones | wrongly wound cones, all one turn short | left after the untangler |
|---|---|---|---|---|---|---|
| blade | 24 | 928 | 928 | 2,032 | 367 | 6,934 (after rounding 8,687) |
| `cad` | 144 | 8,225 | 8,225 | 2,491 | 272 | 1,057 (10,077) |
| `closed` | 468 | 9,376 | 9,375 | 3,689 | 529 | 759 (12,368) |
| `primitives` | 204 | 28,184 | 28,184 | 4,680 | 268 | 330 (28,543) |
| `turnbands_plain` | 48 | 8,257 | 8,246 | 1,805 | 629 | 8,766 (12,915) |
| `blend_plain` | 60 | 3,588 | 3,588 | 2,370 | 652 | 1,223 (4,041) |
- [M] Every flip of the continuous map sits at a vertex the map winds around the wrong number of times. Flips before
  rounding are common where the result is clean (primitives: 108 of 204 runs, 0 folded faces in the output), so
  "flips before rounding" does not separate good runs from bad ones; what is left after the untangler does.

## Which cones collapse (two saved continuous dumps of the blade at 5,541 quads; the inputs differ by one ulp and
give the same counts: one sample)
Prediction written first (from the 2013 paper's first figure): collapsed cones sit closer to their nearest cone.
FAILED: median 2.05 quad edges for collapsed against 1.87 for open cones; 3 of the 19 cones with no neighbour within
3 edges collapse too. My first classification assumed a rotation convention and was wrong; the numbers here are by
the angle itself and check out (all 15 collapsed cones have a flipped triangle in their fan, none of the 69 open).
- [M, one sample] 12 of 43 cones asked for 2.5 pi collapse to 0.5 pi; 3 of 41 asked for 1.5 pi collapse to -0.5 pi.
- [M, one sample] 8 of the 9 half-turn cones have a map angle of pi. [I] The field asks them for 3 pi: with them the
  count matches the solver's own 22 wrongly wound cones.
- [M, one sample] Not tied to constrained edges (6 of 15 collapsed, 43 of 69 open) nor to the fan size (median 6).
- 31 regular vertices are wrongly wound, 19 of them within one ring of a cone.
- [I] The cones that need more than a full turn are the ones the unconstrained least squares gives up.

## What would falsify this
- A dump with frames showing the collapsed cones' targets do not ask for 2.5 pi or 3 pi.
- Other models or targets where the split by cone type is even.

## What I did not re-check
- Anything beyond one model at one target; the frames (not in the dumps); the papers listed as not reachable.
