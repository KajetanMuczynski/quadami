# Track `field-curvature-diffuse`: diffuse the curvature target, then one aligned field solve

Branch `exp/field-curvature-diffuse`, cut from `exp/guide-ring-cycles` at `2f38d469`. Worker plan file (README
rule 10). Lane R: this text, with its arms and lines, is committed before the code. Nothing here changes after
results; at most two named fix rounds, for code defects only.

## Idea and where it comes from
- Ours (`src/AutoRemesher/framefield.cpp`, REFERENCE M5/M6): per face, the principal direction of a curvature
  tensor summed over its three vertices, weighted by certainty² (certainty = |λ1 − λ2| / its global maximum).
  The field is solved 5 times; before solves 2 to 5 the alignment targets are reset to the previous solution,
  so the curvature target acts only in the first solve and the loop then drifts towards the smoothest field.
- metriko (komietty/metriko, MPL-2.0, pinned `7932da98`, `include/metriko/nvec/face_rosy_field.h`, opened as
  source text, `FieldType::CurvatureAligned`): the per-face curvature direction as a 4th-power complex number
  D_f (magnitude kept), diffused once by (M + t·ā·L) D' = M D (M face areas, ā mean face area, L the unit-weight
  connection Laplacian, t = 4), then one solve L u = M D' / ‖D'‖_M. Its comment claims 205 → 138 singularities on
  nefertiti for 3 % alignment loss [not re-checked; their estimate is one face's three dihedrals, ours already
  spans the three vertex rings, so the gain here may be smaller — inferred].
- No metriko code is copied (C++23, and the coordinator's instruction). The change is written here from the
  formula above inside our own `ConstrainedLeastSquares` system. Directional (avaxman/Directional, MPL-2.0) has
  the same building blocks (power field with soft alignment); nothing of it is needed for this size of change,
  so nothing is copied and no MPL file enters the tree.

## Arms (switch `--experiment=field_diffuse=T`, environment `AUTOREMESHER_FIELD_DIFFUSE`)
- **A `base`**: switch unset; the code as it is.
- **B `diffuse`**: T = 4. D_f = c_f·e^{4iθ_f} with c_f = |λ1 − λ2| (before the max normalisation) and θ_f the
  principal direction, for every face that base gives a curvature target (not locked); locked faces have D_f = 0.
  Diffuse: minimise Σ_f A_f |x_f − D_f|² + t·ā Σ_edges |R_e x_f − x_g|² (same transport R_e as the field's
  smoothness rows; its normal equations are metriko's (M + t·ā·L) x = M D). Then certainty'_f = |x_f| / max|x|,
  target x_f / |x_f|, and base's tip rule (no guidance within 8 mean edges of a conical tip) applied to the
  diffused certainty. One field solve: base's smoothness rows and hard locks, alignment rows weighted
  certainty'², right-hand side the diffused target; normalise once. No further iterations.
- **C `once`** (control, switches the diffusion off): T = 0. Raw target and certainty as base, one solve.
  B against C isolates the diffusion; C against A isolates "one aligned solve instead of 5 drifting ones".

Same-bits note: `thirdparty/samemath` and `ci/check_samemath.py` are not on this branch (cut before them); the
new code uses the same `std::` functions as the rest of `framefield.cpp`. Whoever ports it to `master` moves it
to `qm_*` like the rest of the file.

## Measures (all arms, same code; added to the `frame_field` diagnostics record before any run)
- `cones`: `singularity_simplifier.singularities_before` (field singularities before the product's pairing pass)
  and `singularities_after`.
- `align_deg`: mean over guided faces (base's raw certainty > 0 after the tip rule) of the angle, in degrees
  in [0, 45], between the final cross and the raw principal direction, weighted by raw certainty × face area.
  Measured against the raw (undiffused) target in every arm, so B pays for its smoothing here.
- `dirichlet`: mean over interior edges of |R_e p_f − p_g|² of the final unit 4th-power field p.
- Product output (`metrics.py` through `ab.py`): exit status, folded quads, non-quads, irregular vertices.
- Research path: `tmesh_runs.py` lines (stuck, Z1, Z2, Z4, T1, T1s, T2) and `tmesh_slice.py` (solves whose
  quads equal the quantizer's; quads with a corner turned against the face).

## Development set (fixtures' meshes and settings; README rule 3)
The twelve gate fixtures are traced records downstream of the field, so a field change cannot be tested on them
as stored. The development set is their meshes and settings, run fresh with the research flags of the sets
(`--experiment=continuous_retarget=1 --experiment=tmesh=1 --experiment=tmesh_quantize=1
--experiment=tmesh_geometry=1`), plain input + 5 one-ulp replicates (`ab.py --replicates 5`):
- `primitives`, quality, target 1,000: prim_cube, prim_cylinder_open, prim_cone_open, prim_uvsphere,
  prim_icosphere, prim_cone (6 configurations).
- `closed`, fast and quality, targets 150 and 500: torus_0.03, ellipsoid_0.15_0.03, ellipsoid_0.15_0.003
  (12 configurations; a superset of the fixtures' five).
18 configurations × 6 inputs = 108 runs per arm. The whole sets are the coordinator's test.

## Lines (written before the code; sums over the 108 runs of the development set)
- **field-curvature-diffuse-1 (cones)**: Σ cones(B) ≤ 0.9 · Σ cones(A).
- **field-curvature-diffuse-2 (alignment kept)**: mean align_deg(B) ≤ 1.10 · mean align_deg(A).
- **field-curvature-diffuse-3 (nothing breaks, product)**: every run that exits 0 in A exits 0 in B; Σ folded
  quads(B) ≤ Σ(A); Σ non-quads(B) ≤ Σ(A).
- **field-curvature-diffuse-4 (nothing breaks, research path)**: no solve of B is stuck or fails Z1, Z4, T1, T1s
  or T2 unless the same solve of A does (matched by mesh, configuration and replicate; a solve only in one arm
  counts as a failure of that arm), and the slice's quad count equals the quantizer's on every solve of B where
  it does in A.
- **field-curvature-diffuse-5 (report only)**: dirichlet, irregular vertices, turned corners in the slice,
  wall time of the field step; and every measure for C.
Verdict: B **passes** on the development set if lines 1 to 4 hold, and **fails** otherwise; a failing line is
reported as failed. "The diffusion causes it" is claimed only if B also meets line 1 against C (second route:
the intervention that switches the cause off). A pass here is a reason for the coordinator to run the whole
sets, not a result on them.

## Round 2 (Kajetan 2026-12-08: "go ahead with the round"), written before its code
Round 1 failed lines 1 and 4 (`docs/sessions/2026-12-08-field-curvature-diffuse.md`); nothing above changes.
Round 2 tests the round-1 note's guess: keep the diffused target, but keep base's five solves (solves 2 to 5 aim
at the previous solution), so the drift that removes noise-driven cones stays.

### Arms (new switch `--experiment=field_diffuse_solves=N`, N from 1 to 5, read only when `field_diffuse` is set; default 1, round 1's behaviour)
- **A `base`**: switch unset (same folder as round 1: the compiled code is unchanged when unset; checked again by `out_sha`).
- **D `diffuse+drift`**: `field_diffuse=4`, `field_diffuse_solves=5`. Solve 1 as arm B; before solves 2 to 5 the
  targets are reset to the previous solution, as in base. Diffused certainty' stays the weight in every solve.
- **F `dose`** (second route): `field_diffuse=16`, `field_diffuse_solves=5`. Report only, except in the attribution
  rule below.
D against A isolates the diffusion (with T = 0 and 5 solves the code is base exactly: same target, weight and loop).

### Lines (same development set, 108 runs per arm; same measures and script, `field_diffuse_report.py` with D in place of B)
- **field-curvature-diffuse-6 (cones)**: Σ cones(D) ≤ 0.9 · Σ cones(A).
- **field-curvature-diffuse-7 (no harm, product)**: every run that exits 0 in A exits 0 in D; Σ folded or twisted(D)
  ≤ Σ(A); Σ non-quads(D) ≤ Σ(A); mean align_deg(D) ≤ 1.10 · mean align_deg(A).
- **field-curvature-diffuse-8 (no harm, research path)**: line 4's text for D (solves matched by run and order within
  the run; a solve only in one arm counts as a failure of that arm; slice quad count = the quantizer's).
- **field-curvature-diffuse-9 (report only)**: dirichlet, irregular, X1, turned corners in the slice, cones per
  configuration (the icosphere apart), every measure for F.
Verdict: D **passes** if lines 6 to 8 hold, **fails** otherwise. "The diffusion lowers cones" is claimed only if D
meets line 6 and F's cones are ≤ D's (more diffusion, no more cones). A pass is a reason for the whole sets, not a
result on them. This is the last round of this track unless Kajetan asks for another.
