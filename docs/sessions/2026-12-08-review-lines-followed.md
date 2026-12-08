# 2026-12-08 · review · try to break track lines-followed (`f2a51df8`)

- Reviewer thread, branch `exp/review-lines-followed` cut from `exp/lines-followed` at `f2a51df8`. Lane P: no
  pipeline change. Scripts: `tools/bench/review/2026-12-08-lines-followed/` (`route3d.py`, `marked_vs_held.py`,
  `input_marked.py`, `crease_records.py`, `mutate.py`). Outputs in project files `review-lines-followed/`.
- Claim under review (note `docs/sessions/2026-12-08-lines-followed.md`): on the 12 fixtures every unit along a
  held line gives one quad edge; the only shortfalls are stubs at reduced (non-critical) line ends and one piece
  dropped by step Z. No paper opened. Fixtures only, one replicate: **unconfirmed**.

## Verdict
**Not broken inside held lines.** A second route in 3D (H taken before step Z, no whole points, no map) finds the
same quad edges and the same shortfalls. **But "held" is narrower than "marked":** before the T-mesh, the product
drops 1.8 % to 20.6 % of the hard-edge length (mostly the acute filter), and the held pieces end exactly where
those cuts are. The claim is true as stated; it does not cover that loss, and it is the larger one.

## Measured [M]
3D route (`route3d.py`): H = the flagged mesh edges of the traced record (`G`: borders and hard edges with a
constraint), split at vertices of H-degree not 2; quad vertices within `1e-9 x diag` of H, ordered by arc length;
consecutive pairs covered if they share a quad edge.

| solve | covered quad edges (route P: present) | uncovered inside | whole pieces lost | covered share of H | end stubs |
|---|---:|---:|---:|---:|---:|
| ellipsoid 0.003 t150 u1 | 38 (38) | 0 | 0 | 0.9412 | 4 |
| ellipsoid 0.003 t150 u2 | 44 (44) | 0 | 0 | 0.8976 | 6 |
| ellipsoid 0.003 t500 u2 | 63 (63) | 0 | 0 | 0.9667 | 3 |
| ellipsoid 0.03 t150 u0 | 16 (16) | 0 | 0 | 0.9739 | 2 |
| torus 0.03 fast t150 u0 | 133 (133) | 0 | 0 | 1.0000 | 0 |
| 4 primitives with H | 414 (414) | 0 | 0 | 1.0000 | 0 |

- Every H junction (cube corners, 8) is a quad vertex. Every covered edge off a border has exactly 2 quads.
- On u2 the 3D stub share 0.1024 = route P's 0.0973 x (1 - 0.0056) + 0.0056, the Z loss. The two routes agree.
  The note's "step Z loses 0.0187 of held length" is 0.0187 in length units, which is 0.56 % of H, not 1.87 %.
- Hard edges that never get a constraint, from the product's own `crease_constraints` record. The fixtures do not
  keep it; `crease_records.py` re-made the inputs and ran the CLI, and the traced `tgeom` is byte-equal to each
  fixture's:

| solve | constrained | misaligned | acute | re-rounded |
|---|---:|---:|---:|---:|
| ellipsoid 0.003 t150 u1 | 98.2 % | 1.8 % | 0 | 0 |
| ellipsoid 0.003 t150 u2 | 79.4 % | 1.2 % | 19.4 % | 0 |
| ellipsoid 0.003 t500 u2 | 93.7 % | 0.3 % | 6.0 % | 0 |
| ellipsoid 0.03 t150 u0 | 77.1 % | 3.2 % | 19.7 % | 0 |
| torus 0.03 fast t150 u0 | 98.2 % | 0 | 1.8 % | 0 |
| torus 0.03 quality t150 u5 | 84.5 % | 1.3 % | 14.1 % | 0 |
- The `closed` inputs have no sharp edge at all (`input_marked.py`, product rule at 90 deg, on the regenerated
  input): their held lines are rims that the remesher made sharp, not marked lines. In the 12 fixtures the only
  lines of the "marked" kind are the cube's 12 edges and the borders of the open cone and cylinder. Icosphere and
  UV sphere have no H; torus u5 fails X1. Of the 12 fixtures, 9 measure anything.
- Damage (`mutate.py`): on every solve where it applies, both routes catch a flipped quad pair (+1) and a moved H
  vertex. A crack (quads on one side get their own copies of the H vertices, so the line becomes a border of the
  output) is mostly **not** caught: route P reports 2 missing of 133 on the torus. Neither route checks that an
  edge on H has a quad on each side. On the real outputs it does (see above), so this changes no number today.

## Checked [C]
- No loss inside a held line on the fixtures: route P and the 3D route, which share only the pipeline that makes
  the quads, give the same 414 + 294 edges, 0 inside, and the same stub shares.
- Hard length lost before the T-mesh: the product's record (table above) and a recount on the traced mesh
  (`marked_vs_held.py`) both find a loss on all six `closed` solves. They do not agree in size (recount 4.3 % to
  58.9 %): the recount classifies the remeshed mesh, the product classifies its own earlier mesh. The record is
  the number to use.

## Inferred [I]
- The 14 reduced ends are mostly the ends of a rim that was already cut before the T-mesh. On u1 all 6 held-piece
  ends continue into sharp, not-held edges (`marked_vs_held.py`). This is a mesh-edge count, not a check of cause.
- "The stub lies under a quad edge that runs on": the H end point is 0.0002 to 0.197 of an edge length off the
  nearest quad edge out of the end-most vertex. That is the same scale as the chord gap on covered edges (up to
  0.204), so it is consistent but does not decide.

## What would falsify this
- A whole-set run with an uncovered pair inside a piece, a lost piece, or a cracked line.
- `crease_constraints` on the whole sets showing no acute or misaligned drops.

## What I did not test
- Whole sets, replicates, the blade (not read). Torus u5 (X1).
- Marked lines in Kajetan's sense on curved surfaces: no fixture has one. `marked`/`guides` sets were not run.
- Why the acute filter drops these edges, and whether held ends could be kept as quad vertices.
- Folds or orientation of the quads along H; near-miss vertices (3 and 1 within `1e-3 x diag` of H, not on it).
