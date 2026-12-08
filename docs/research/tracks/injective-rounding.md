# Track injective-rounding: rounding that keeps the map locally injective

Branch `exp/injective-rounding`, cut from `exp/guide-ring-cycles` at `2f38d469`. Lane R (a rule with arms), written
2026-12-08 before any code of this track. Nothing here changes after results.

## What and why
The product rounds the cover's integers greedily in about ten batches (TODO 3.3), each batch fixed at its nearest
lattice value and the rest re-solved by plain least squares, then untangles two rings around what is folded
(TODO 3.8). Nothing keeps a triangle from turning over while an integer is fixed. Directional
(github.com/avaxman/Directional, MPL-2.0, commit `25738730`, `include/directional/Deprecated/iterative_rounding.h`,
`IterativeRoundingTraits.h`, `SIInitialSolutionTraits.h`) rounds one integer at a time, each step a
Levenberg-Marquardt solve (SaddlePoint, github.com/avaxman/SaddlePoint, MPL-2.0, commit `b18b8652`, `LMSolver.h`,
`DiagonalDamping.h`) of: the integration energy, a small pull to the previous solution, a stiff penalty holding
every fixed integer, and a barrier that is infinite at a zero-area triangle. A step that would turn a triangle over
has infinite energy and is refused. If the penalty cannot bring the integer onto the lattice, rounding "failed".

Sources, and how they were read (2026-12-08):
- Directional and SaddlePoint: shallow clones, the five files above read in full.
- Bommes et al. 2013, Integer-Grid Maps (project file `papers/Bommes2013-IGM.pdf`, PDF text via pdftotext,
  sections 2 to 4 read). It does NOT do this: it keeps orientation with convex trisector constraints (its eq. 4)
  and a branch-and-cut solver (CPLEX) on a decimated mesh. The coordinator's brief called the method
  "Bommes 2013-style"; the method tested here is Directional's, not the paper's. The paper's Table 1 is the
  motivation only (greedy rounding with stiffening fails at coarse sizes).
- metriko's copy (`iter_rounding*`, `injective_barrier.h`) is not used (brief: unfinished, uncredited).

Where it acts: only the product path (rounded cover, then libQEx). The research path's T-mesh is traced on the
continuous map before any integer is rounded (`quadparameterizer.cpp`, iteration 0), so its numbers cannot change.
Line IR-6 checks that.

## Code (behind a switch, default off)
`--experiment injective_rounding=one` (arm B) or `=batch` (arm C); unset is arm A. New file
`src/AutoRemesher/injectiverounding.{h,cpp}` under MPL-2.0 with Directional's and SaddlePoint's notices (the
barrier, the LM loop and the one-at-a-time order are adapted from them); GPL-3.0-or-later code calls it.
C++14, no new dependency (Eigen is vendored). Serial, so the result does not depend on threads.

Adaptation to our cover, fixed now:
- Variables: every kernel variable of the island's cover (`MixedIntegerLeastSquares`). Integers: kernel variables
  with a period p; lattice p Z; a bounded variable rounds to the nearest lattice value not below its bound (the
  product's rule).
- Residuals, as Directional's (energy = squared norm): integration = the product's cover rows, each times
  sqrt(w / mean w) / l, l = root mean square of the rows' targets (so one row is about |J - I|, as Directional's
  normalised gradient rows are); closeness 0.01 (x - x_prev); fixed integers 1e5 (x - r) / p; barrier
  1e-4 (1 / g(t) - 1) per guarded face, g(t) = (t/s)^3 - 3 (t/s)^2 + 3 t/s, s = 0.5, zero for t >= s, infinite for
  t <= 0. t = det of the face's map from its target triangle (frame coordinates times the continuous rescale
  factor), so t = 1 is the ideal. Directional's t is the cross product of the field's vectors over their lengths;
  for our one det per face this is the same up to the normalisation chosen here.
- LM as SaddlePoint: Gauss-Newton matrix plus lambda times its diagonal, lambda from 0.01, /10 after a step that
  lowers the energy to a finite value, x10 otherwise; at most 100 iterations; stop when the energy changes by less
  than 1e-7, the step is shorter than 1e-7 or the gradient's largest entry is below 1e-7 (SaddlePoint stops on
  the last only when verbose: a defect there, not copied). Sparse Cholesky, pattern analysed once.
- Start: the continuous solve, then the whole island untangled as `continuous_retarget` does (Untangler, patience
  60, at most 300 rounds). A face still not positive (exact orient2d) is not guarded and is counted.
- Order: arm B fixes the unfixed integer closest to its lattice (ties by index), one LM solve each; an integer
  within 1e-6 of its lattice is fixed without a solve (Directional's). Arm C fixes the product's batch (all within
  1e-3 plus the closest ceil(m/10) of the rest, counted at the first pass), one LM solve per batch.
- Success check after each solve (Directional's post-check): every fixed integer within 1e-6 p of its value.
  Directional stops at the first failure; here (to give the pipeline a full rounding) the step's integers are set
  to their values anyway, faces that turn non-positive are dropped from the barrier and counted, and rounding
  goes on. A run "succeeds" only with no failure.
- At the end every fixed integer is set exactly to its lattice value; then the product's two-ring untangle runs as
  in arm A.

## Arms
- A: the branch as cut (greedy batched rounding, two-ring untangle).
- B: `injective_rounding=one`.
- C: `injective_rounding=batch`.

## Lines (per arm, fixed before results)
- IR-1 (by construction; a failure is a code defect): in B and C, no face guarded at the start of rounding and
  never dropped is non-positive (exact orient2d) after rounding. Field `ir_new_folds` = 0 on every run.
- IR-2 rounding success: share of island solves with no failure (`ir_failures` = 0). B or C "works" at >= 90 %.
- IR-3 folds of the map: sum over the set of flipped UV triangles after rounding (`rounded`) and after untangling
  (`untangled`, what the extractor sees). Better than A: final sum B/A <= 0.75 on both test sets, and runs worse
  than A in all replicates fewer than runs better in all replicates.
- IR-4 the product's output, from `metrics.json` (`ab.py compare`): non-quads, folded quads, SJ <= 0 and runs
  with a wrong genus or holes. Not worse: each sum <= 1.05 x A, genus failures not more than A.
- IR-5 time: geometric mean of run time B/A and C/A. Reported always; a product candidate needs <= 3.
- IR-6 research path untouched: with `--experiment tmesh=1 --experiment tmesh_quantize=1` the `tmesh_*` and
  `tq_*` fields of B equal A's on the development runs.

Verdict: an arm goes on (to whole sets and then the product) iff IR-1 holds, IR-2 >= 90 %, IR-3 and IR-4 hold on
both test sets. Else it is reported as failed, with the line it failed.

## Sets
- Development: the meshes of the 12 gate fixtures (`tools/bench/gate/fixtures`), at the fixture's resolution and
  target, through `tools/bench/ab.py run --only`, plain + 5 replicates. The fixtures themselves are T-mesh records
  and do not exercise rounding.
- Test (the coordinator's): `primitives` and `closed` with `ab.py`, 5 replicates, A against B and C.
