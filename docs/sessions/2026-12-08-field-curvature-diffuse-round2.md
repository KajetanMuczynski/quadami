# 2026-12-08 · cloud thread "Test curvature-diffused cross field" · track field-curvature-diffuse, round 2: fails

- Repos/commits: plan round 2 `dc200ba` (before code), switch `field_diffuse_solves` `1fdcc2f`
  (`src/AutoRemesher/framefield.cpp`), this note in the head commit. Cut from `exp/guide-ring-cycles` `b2d37978`.
- Did: arm D (`field_diffuse=4`, `field_diffuse_solves=5`: diffused target in solve 1, then base's drift) and
  arm F (`field_diffuse=16`, 5 solves; dose, second route), 108 runs each on the round-1 development set; A is
  round 1's folder (at `1fdcc2f` with no switch, `out_sha` identical to it on 108 of 108 [M]).
- Verdict: **D fails** lines 6 and 8; line 7 holds. No line, set or arm changed; no fix round used.

## Measured (`tools/bench/field_diffuse_report.py`, D passed as arm B and F as arm C)
| arm | exit 0 | field cones | after pairing | align ° | dirichlet | folded or twisted | non-quads | irregular |
|---|---|---|---|---|---|---|---|---|
| A base | 108 | 2234 | 955 | 4.03 | 0.0904 | 215 | 4 | 928 |
| D T=4, 5 solves | 108 | 2130 | 981 | 3.81 | 0.0828 | 184 | 2 | 983 |
| F T=16, 5 solves | 108 | 1951 | 975 | 4.10 | 0.0807 | 185 | 2 | 956 |

| line | result |
|---|---|
| 6 cones D ≤ 0.9·A | **fails**: 2130 vs 2234 (−4.7 %). Icosphere 540 → 468; torus 277 → 237; ellipsoid_0.15_0.03 798 → 811 |
| 7 exits, folded, non-quads, align | holds: 108/108, 184 ≤ 215, 2 ≤ 4, 3.81 ≤ 4.44 |
| 8 research path | **fails** by the written rule: no Z/T line fails on any solve of D (A: one Z1), but 2 runs have a traced solve only in D and 3 only in A (the run gains or loses its tmesh dump); the slice's quad count equals the quantizer's on every solve both arms have |
| 9 report | X1 90/93 (A), 90/92 (D), 89/93 (F); turned corners 471 / 492 / 465; irregular vertices +6 % (D) and +3 % (F) after pairing although field cones drop |

- [M] F has fewer cones than D (1951 vs 2234 for A, −12.7 %), mostly the icosphere (252); F is report-only, so this
  is no pass, and the attribution claim needs line 6, which failed.
- [I] The pairing pass hides most of the field's difference: cones after pairing are 955 / 981 / 975, so fewer field
  cones did not give fewer irregular vertices in the output; they rose.

## What would falsify this
Other sums from the same commits and folders; or `singularities_before` not being the field's cone count.

## What I did not re-check
Whole sets and the blade (not run for a failing arm). No fresh disprover (a failure, not a headline). Why runs gain
or lose their tmesh dump between arms was not traced.
