# 2026-12-08: track injective-rounding, results on the development meshes

Branch `exp/injective-rounding` (cut from `exp/guide-ring-cycles` at `2f38d469`). Plan and lines:
`docs/research/tracks/injective-rounding.md`, committed and pushed at `a364c92` before the code (`76c8f59`).
Lane R. Verdict: **failed** (lines IR-2 and IR-3). Whole sets not run: the verdict rule needs every line on the
development meshes first.

## What was run
- Arms A (branch as cut), B (`--experiment injective_rounding=one`), C (`=batch`).
- The meshes of the 12 gate fixtures at the fixtures' resolution and target, `tools/bench/ab.py run HEAD
  --replicates 5 --cmake-arg=-DAUTOREMESHER_BUNDLED_TBB=ON` (11 run groups x 6 = 66 runs per arm). Primitives made
  with `make_primitives.py` (bpy 5.x from pip), closed meshes with `make_synthetic.closed_set()`.
- Lines from `tools/bench/injective_rounding_report.py lines A B C`; SJ <= 0, genus: `ab.py compare`.
- One run, `torus_0.03` fast t150 u5, stayed in libQEx's vertex generation in B and in C (stack checked with gdb
  in B); I killed each after 10.5 min (rc -15). A ends on that input with 3 quads and the wrong genus. The
  report leaves the run out on every side (65 paired runs); `ab.py compare` leaves out its run group.

## Results [M] (65 paired runs; sums)
| line | A | B (one) | C (batch) |
|---|---|---|---|
| IR-1 guarded faces turned over | - | 0 | 0 |
| IR-2 islands rounded with no failed step | - | 32 / 65 (49 %) | 33 / 65 (51 %) |
| failed steps / faces dropped from the barrier | - | 349 / 4,496 | 191 / 5,621 |
| flipped UV triangles after rounding | 993 | 1,421 | 2,513 |
| IR-3 flipped after untangling (what libQEx sees) | 91 | 126 (x1.38) | 100 (x1.10) |
| run groups worse / better than A in all 6 replicates (final flips) | | 0 / 1 of 11 | 0 / 1 of 11 |
| IR-4 non-quads | 0 | 0 | 0 |
| IR-4 folded output faces (metrics) | 116 | 97 | 110 |
| IR-4 output topology same as input | 65 | 65 | 65 |
| IR-5 wall time, geometric mean of B/A, C/A | | 5.1 | 3.2 |
| IR-6 `tmesh_*`, `tq_*` equal with the switch | | 8 of 8 (5 closed, 3 primitive inputs) | |

`ab.py compare` (closed: 4 run groups, primitives: 6): SJ <= 0 sums x0.92 (B) and x1.32 (C) on closed, 0 on both
sides on primitives; topology fixed none, broken none; no run separated in all replicates on flips.

Verdict by the plan: IR-1 holds; IR-2 fails (needs >= 90 %); IR-3 fails (needs <= 0.75); IR-4 holds; IR-5: B
fails the product cap of 3, C at 3.2 also. **Both arms fail.**

## What the numbers say [I]
- The barrier does what it promises (IR-1: no guarded face turns over), but in half the islands the stiff
  penalty cannot bring an integer onto the lattice without some face reaching zero area. Directional stops
  there; this adaptation sets the integer anyway, and the faces that then fold are what makes the rounded map
  worse than greedy rounding (rounded flips x1.4 and x2.5).
- Part of the failures is the iteration cap, not a wall: on `ellipsoid_0.15_0.003` quality t150 (one run,
  unconfirmed, diagnostic switch `AUTOREMESHER_INJECTIVE_ROUNDING_ITERATIONS`, not an arm) failed steps were 13,
  8 and 7 of 28 at 100, 1,000 and 5,000 LM iterations, at 6, 22 and 55 s of rounding. A Gauss-Newton step that
  runs along a barrier crawls. Raising the cap would not reach the 90 % line on this run.
- It does not touch the research path: the T-mesh is traced on the continuous map before rounding (IR-6 is a
  check of that). Its only possible use is the product path (rounded cover to libQEx).

## What would do better [I]
- A rounding that tests a value before it commits to it: on a failed step try the lattice value on the other
  side (the product already has `AUTOREMESHER_ROUND_LOOKAHEAD` for energy), or Bommes 2013's real method (convex
  trisector constraints, branch and bound over the integers, on a decimated mesh). Either is a new rule with new
  lines, not a fix round of this one.
- For the guarantee goal, rounding the cover is not on the path at all (the whole numbers come from the T-mesh
  quantizer). I would not spend more on this track before steps O and X.

## What would falsify this
- A defect in `injectiverounding.cpp` that makes LM fail where it should not, e.g. a gradient that does not
  match the energy. Not tested with finite differences.
- The row normalisation (my choice, written in the plan) making the barrier too weak or too strong against the
  integration rows; Directional's weights are tuned for its own units.
- On the whole sets the arms could behave differently; not run.

## What I did not re-check
- No second route for the failure cause (the iteration-cap probe is one run).
- No fresh disprover. Whole sets (`primitives`, `closed`) not run. The blade not run.
- IR-6 was run without `continuous_retarget`, which the research sets use.
- `flips_cont` differs between arms in `ab.py compare` although the continuous solve is the same code; I guess an
  island that is run again after a bad extraction adds its own continuous flips (not checked).

## Sources and licences
Directional (`25738730`, MPL-2.0) and SaddlePoint (`b18b8652`, MPL-2.0): read in full,
`Deprecated/iterative_rounding.h`, `IterativeRoundingTraits.h`, `SIInitialSolutionTraits.h`, `LMSolver.h`,
`DiagonalDamping.h`. `src/AutoRemesher/injectiverounding.{h,cpp}` adapts their barrier, LM loop and order
and keeps the MPL-2.0 notice with both copyrights. Bommes et al. 2013 (`papers/Bommes2013-IGM.pdf`): PDF text,
sections 2 to 4; it is not the method tested here.
