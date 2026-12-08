# 2026-12-08 · cloud thread "Make quantized numbers a valid mesh" · numbers-are-a-mesh point 5: repair prototype
- Repos/commits: `exp/numbers-are-a-mesh`. The design and lines (numbers-are-a-mesh-2) were committed at `0496f521`,
  before this code. Lane P on the 12 fixtures. Unconfirmed: the whole sets and the blade are the coordinator's run.
- Did: `tools/bench/numbers_repair.py` (rule R1 to R4, lines NM2-L1 to L5, `--rewrite` for L6 through the slice).
  `numbers_mesh.build` now also returns its map detail and counts components with 2 quads or fewer (definition (c)).

## Measured [M], fixtures
| set | solves | needed a repair | strips | lines L1 to L5 | quads before -> after |
|---|---|---|---|---|---|
| closed | 6 | 1 (torus_0.03/quality-t150/u5) | 2 | hold on 6 of 6 | 1,663 -> 1,816 |
| primitives | 6 | 0 | 0 | hold on 6 of 6 | 5,874 -> 5,874 |

L6, the slice (`tmesh_slice.py` with `qex_map`), on `closed` before and after the repair:
| | extractor | quads out / quantizer's | folded quads |
|---|---|---|---|
| quantizer's numbers | fails on u5 ("vertex rotation does not close") | 928 / 928 on the other 5 | 30 on 4 solves |
| repaired numbers | holds on 6 of 6 | 1,372 + 444 = 1,816 / 1,816 | 44 on 5 solves (u5: 14 of 444) |

The other five solves are untouched (L3), and their slice rows are the same as before. On u5, the two strips take the
quad count from 291 to 444 (+53 %, with a target of 150). Taking the tube from one edge round to three makes every
quad row along it longer. That is the cost of the greedy cheapest strip, and it is large.

## What would falsify this
- A solve of the whole sets where L1, L2, L3 or L5 fails, or where the repair hits its cap or finds no strip.
- One of the 10 `closed` solves whose slice still fails after the repair (L6).

## What I did not re-check
- The whole sets and the blade (not here). Only one fixture needed a repair, so the method has one success.
- That the extracted OBJ of u5 loads into Blender unchanged (the slice's X1 tests manifold output; Blender was not
  run on it).
- Whether a cheaper repair exists: the greedy takes the first candidate's cheapest strip, which is not a global least
  change. The +53 % says a better choice is worth looking for.
- Steps Z and T run on the repaired numbers inside the slice (S1T holds on 6 of 6). The gate's own Z and T lines
  were not run on the repaired folder.
