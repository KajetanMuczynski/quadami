# 2026-12-08 · cloud thread "Test curvature-diffused cross field" · track field-curvature-diffuse: fails

- Repos/commits: branch `exp/field-curvature-diffuse` from `exp/guide-ring-cycles` `2f38d469`. Plan before code
  `358251f`; code `f96e98f` (`--experiment field_diffuse=T`, `src/AutoRemesher/framefield.cpp` only); report script
  and this note in the head commit.
- Did: wrote the track's arms and lines (`docs/research/tracks/field-curvature-diffuse.md`), then the switch: the
  per-face curvature target as a 4th-power vector of length certainty, diffused by (M + T·ā·L) x = M D, then one
  aligned field solve (B, T = 4); control C (T = 0: one solve on the raw target); A is the code as it was.
  Idea from metriko `7932da98` `include/metriko/nvec/face_rosy_field.h` (opened as source text); no code copied,
  nothing from Directional needed. Measures `align_deg`, `dirichlet` added to the `frame_field` record.
- Verdict: **B fails** on the development set (lines 1 and 4). Unchanged lines, no tolerance added.

## Measured (108 runs per arm: 9 fixture meshes, 18 configurations, plain + 5 replicates, research flags of the sets)
Script: `tools/bench/field_diffuse_report.py` over `ab.py` run folders (`f96e98f`, keys `+e4f180e8` A,
`+ca10be3f` B, `+e2a26197` C) and the `tmesh_runs.py` / `tmesh_slice.py` files of each arm.

| arm | runs exit 0 | field cones | cones after pairing | align ° | dirichlet | folded or twisted | non-quads | irregular |
|---|---|---|---|---|---|---|---|---|
| A base | 108 | 2234 | 955 | 4.03 | 0.0904 | 215 | 4 | 928 |
| B diffuse T=4 | 108 | 2582 | 951 | 3.00 | 0.0923 | 165 | 0 | 926 |
| C one solve | 108 | 2574 | 979 | 2.63 | 0.0969 | 177 | 0 | 937 |

| line | result |
|---|---|
| 1 cones B ≤ 0.9·A | **fails**: 2582 vs 2234 (+16 %). Icosphere 540 → 912; all other configurations 1694 → 1670 (−1.4 %) |
| 1, second route B ≤ 0.9·C | fails: 2582 vs 2574 |
| 2 align B ≤ 1.10·A | holds: 3.00 vs 4.03 |
| 3 exits, folded, non-quads | holds: 108/108, 165 ≤ 215, 0 ≤ 4 |
| 4 research path | **fails**: no Z/T line fails on any solve of B (A: one Z1), but the solve sets differ (3 solves of A have no counterpart in B, 1 solve of B none in A); by the written rule that is a failure; slice: the 2 solves "lost" are the A solves with no counterpart. Quads equal the quantizer's on 92/93 (A), 91/91 (B), 92/92 (C) |
| 5 report | X1 holds on 90/93 (A), 86/91 (B), 87/92 (C); turned corners in the slice 471 / 492 / 555; field_ms not comparable (A's record is its fifth solve, which reuses the factorisation) |

- [M] With the switch unset the output is byte-identical to `358251f` on all 108 runs (`out_sha`).
- [I] The rise in cones is from dropping the five drifting solves, not from the diffusion: C has as many cones
  as B (2574 vs 2582) and the icosphere, where curvature is only meshing noise, carries it (972 C, 912 B, 540 A).
  The drift towards the smoothest field is what removes noise-driven cones there. Second route for this: none yet
  (would be B with five solves, or a larger T; both are new arms and are not run after results).
- [I] metriko's 205 → 138 was against a one-face estimate; ours already sums three vertex rings, so diffusion has
  less noise to remove here.
- Fix rounds used: 1, in the report script only (solves matched by run and order, since the record number moves
  when the field changes; line 4's slice part reads the quad count only, as written). No pipeline change.

## What would falsify this
Re-running the same commits gives other cone sums (the CLI is deterministic per build), or `singularities_before`
is not the field's cone count (it is read before the pairing pass in `parameterizer.cpp`).

## What I did not re-check
The whole sets and the blade (coordinator's test; with lines 1 and 4 failing there is no reason to run them for B).
No fresh disprover was run: the result is a failure, not a headline claim. The C-vs-B attribution has one route.
Same-bits: `thirdparty/samemath` is not on this branch; the new code uses `std::` like the rest of the file.

- Next: if anything, a new plan (new arms written first): diffusion kept, plus the five-solve drift (diffused target
  in the first solve only), or diffusion with T scaled to the field's resolution. Not started.
