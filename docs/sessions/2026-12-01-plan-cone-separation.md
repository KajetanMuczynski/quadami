# 2026-12-01 · Claude (cloud thread) · PLAN, committed before its runs: keep cones a cell apart (Bommes et al. 2013, 3.3)
- Repos/commits: exp/guide-ring-cycles, this commit (`cone_separation=1`, off by default).
- Asked (Kajetan): patch first; replace what needs replacing.
- Why: in the one instrumented run 37 of 75 healthy cones lost their winding at rounding. The 2013 paper names the
  cause (cones nearer than one cell in the relaxed map snap onto one lattice point) and the remedy (a lower bound of
  1 on the larger coordinate difference of each such pair, sign as in the relaxed map). Re-implemented from the paper
  on the lower-bound mechanism the guide rings added. The system is built twice (the pairs are known only after the
  relaxed solve); a version meant to stay would build it once in two steps.

## Runs (blade, 24 = 4 targets x 6 inputs, fold fallback off, as every rounding test so far)
Arms: even lattice + separation; `cover_lattice=cones` + separation. References on the same inputs: even 278 folded
(14 runs with 5+, 66 non-quads, 3 traced); cones 72 (5, 0, 0).

## Gate (is the constraint really applied?)
`cone_separations` > 0 in at least 20 of 24 runs and `cone_separations_bounded` at least 80 % of it. Otherwise the
bounds were eliminated away: VOID, fix the mechanism, not a result about the idea.

## Pass and fail, per lattice
- Pass: folded faces at least 30 % below the lattice's reference (even <= 194, cones <= 50) and non-quads and traced
  runs not above it.
- Fail: within 20 % of the reference, or above it.
- Between: partial.
Then, only for an arm that passes or is partial: lines kept and line length followed with the fallback on (blade and
whole axe), Kajetan's three models, `cad` and `closed` for harm. Same thresholds as the lattice test of this morning.

## Collisions
Same inputs and counter as the rounding tests of 11-30 and of this morning. The line-length measure is new today
(`tools/bench/line_coverage.py`, added with this commit): even lattice 40 % balanced, 83 % keep; cones 76 %, 89 %.
