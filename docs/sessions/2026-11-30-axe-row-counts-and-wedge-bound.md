# 2026-11-30 · Claude (cloud thread) · The axe: rounding moves the rows between lines; the wedge: a rescale bound
- Repos/commits: exp/guide-ring-cycles 5f419a4 (switches `cover_dump`, `cell_ratio_max`; off by default); baseline
  master 76a81ac. Follows `2026-11-30-axe-rounding-and-size-lane.md`.
- Asked (Kajetan): run the two next tests without waiting for his `.blend` files.

## 1. The axe: which rounding decisions go wrong
Method: `cover_dump` writes the map of every stage; offline, for every sampled edge of a marked line, the first
constrained line facing it is found by walking the faces without crossing a constrained edge, with the charts
unfolded across seams, and the rows of quads between the two are read before and after rounding. Blade with its
marks, fallback off, 6 inputs at two targets. Rounding to the nearest integer would move a row count by at most 0.5.

| 5,541 quads | edges moved by more than 1.5 rows | rounded flips | folded |
|---|---|---|---|
| u0 | 44 % | 2,693 | 61 |
| u4 | 46 % | 1,732 | 61 |
| u1 | 33 % | 924 | 27 |
| u2 | 38 % | 539 | 21 |
| u5 | 13 % | 140 | 10 |
| u3 | 13 % | 76 | 3 |

At 1,385 quads: 2-9 % in five runs (46-124 flips) and 39 % in one. Before rounding, 6-8 % of the sampled edges
already read as "no row or a negative one": the floor of this measure (the walk can reach a line around a corner).
- [M] In the runs that fail, rounding shifts the row count between a marked line and the line facing it by more
  than 1.5 rows on a third to half of the marked edges; in the runs that pass, on about an eighth.
- [C, code] The translations of the cover have period 2 (`setVariablePeriod(uvVariables + t, 2)`, upstream), so
  one rounding step can move a chart by a whole row; the greedy batches then let the rest adapt and round again.
  Not tested: whether the period, the order of rounding, or both carry the drift.
- [M] Correction of yesterday's reading: over all 24 runs the rounding flips are not concentrated between lines
  that run close together. By zone, against the share of the surface: at one line x2.2, in the strip between the
  two rim lines x1.8, between the rim and a panel line x1.1, open surface x0.3. They sit at marked lines in general.

## 2. Why cad_wedge lost its creases with `size_creases=ignore`
- [M] Its continuous map then has 4.8-5.1 times too few cells (master: 1.7-2.1). `matchCellCount` does not rescale
  beyond a ratio of 4, so the run comes out with 196 / 836 faces for 1,000 / 4,000 asked, counts as unfaithful
  (under half the target) and the sharp-edge fallback drops every crease. Not thin-part sizing: a variant that
  sized thin parts on purpose changed nothing there (not committed).
- `size_creases=ignore` + `cell_ratio_max=16`, plain + 5 replicates:

| | master | ignore | ignore + bound 16 |
|---|---|---|---|
| bands, zigzag folded / runs with a fold of 36 | 104 / 22 | 3 / 2 | 3 / 2 |
| cad_wedge coverage / hausdorff | 0.96 / 0.010 | 0.16 / 0.036 | 0.87 / 0.021 |
| cad_csg_bracket_rot | 0.31 / 0.038 | 0.19 / 0.074 | 0.19 / 0.074 |
| cad_cylinder | 0.86 / 0.006 | 0.82 / 0.007 | 0.82 / 0.007 |
| boxes, chamfer box | | unchanged | unchanged |

- [M] The bound explains most of the wedge; the bracket still loses a third of its crease coverage and doubles
  its distance error. Still a trade. Prediction (wedge at 0.9 or more, every mesh within 0.03) failed.
- Not known: why the continuous map is 5 times short of cells on the wedge with a uniform size; why the bracket
  needs the small quads at creases (it has features smaller than a quad at these targets [I]).

## What would falsify this
- The row-count measure on unmarked runs, or on the bands, shows the same large moves without flips.
- A fresh worker's own unfolding gives different row counts on the same dumps.
- Translations with period 1 (if valid at all) leave the drift unchanged.

## What I did not re-check
- The measure samples every sixth marked edge and takes the first facing line only; 12 runs, one model.
- No fresh worker; no public set beyond `cad`; no cpu cost.
