# 2026-12-08 · track critical-ends · marked-line ends as quad vertices (fixtures)

- Branch `exp/critical-ends` from `exp/guide-ring-cycles` at `1c015f2d`. Plan, rule and lines before code:
  `docs/research/tracks/critical-ends.md` (`a76a958`). Code: `src/AutoRemesher/tmesh.cpp` (`vertexNode`, switch
  `--experiment critical_ends=1`), `tools/bench/critical_ends.py` (makes the six `closed` fixtures again with the
  CLI, line 0, line 5 table). `numbers_mesh.py` (`072a2f84`) and `lines_followed.py` (`f2a51df8`) copied
  unchanged to `tools/bench/review/2026-12-08-critical-ends/` (run with `PYTHONPATH=tools/bench`).
- No paper opened for this note; Campen 2015 section 9.1 and Lyon 2019 section 5.2 are cited through the code's
  comments and the 12-02 notes.
- Run (Release, bundled TBB, `qex_map` per `bench/qex_map.cpp`):
  `critical_ends.py make build/cli/autoremesher-cli WORK A|B RUN_A|RUN_B`, `critical_ends.py same FIXTURES/closed
  RUN_A/closed`, `critical_ends.py table RUN_A RUN_B`; then on each run folder `tmesh_runs.py run`/`summary`,
  `tmesh_slice.py run`/`summary`, `lines_followed.py run`, `numbers_mesh.py`, `complex.py` (set `closed`).
  Outputs in project files `critical-ends/`. **Fixtures only, one replicate: unconfirmed.**

## Verdict on the fixtures
All lines hold: every held-line end is on a whole point in arm B, and no solve became unusable. The cost is on
two of the four solves with reduced ends: more quads, much higher quantizer energy, more folded quads.

## Lines [M]
| line | result |
|---|---|
| 0 switch off | holds: arm A's traced record equals the fixture's on 6 of 6 (all fields but `input`, `*_seconds`) |
| 1 ends on grid points | holds: ends not whole 15 -> 0 (14 "node, not critical" and 1 "no node" -> none) |
| 2 numbers still a mesh | holds: mesh on 5 of 6 in both arms by `numbers_mesh.py` and by `complex.py`; the sixth is torus quality u5 in both (known) |
| 3 no new extractor failure | holds: X1 on 5 of 6 in both arms (torus quality u5 fails in both, known); quads = quantizer's everywhere |
| 4 Z and T | holds: stuck 0 in both; T1, T1f, T1s, Z2, Z4, T2 6 of 6 in both; Z1 5 -> 6 of 6 (ellipsoid 0.003 t150 u2 now holds) |
| 5 quantizer | holds: `tq_failure` 0 on 6 of 6 in both |

## Line 6, reported [M]
| solve | coned ends | critical nodes A -> B | energy A -> B | largest ratio A -> B | quads A -> B | folded quads A -> B | stub share A -> B |
|---|---:|---|---|---|---|---|---|
| ellipsoid 0.003 t150 u1 | 4 | 15 -> 19 | 12,580 -> 156,489 | 46.3 -> 272.5 | 185 -> 238 | 11 -> 17 | 0.059 -> 0 |
| ellipsoid 0.003 t150 u2 | 6 | 22 -> 28 | 4,908 -> 11,889 | 41.2 -> 57.0 | 238 -> 275 | 7 -> 16 | 0.097 -> 0 |
| ellipsoid 0.003 t500 u2 | 4 | 19 -> 23 | same | same | 547 -> 547 | 7 -> 7 | 0.033 -> 0 |
| ellipsoid 0.03 t150 u0 | 2 | 18 -> 20 | same | same | 217 -> 217 | 5 -> 5 | 0.026 -> 0 |
| torus 0.03 fast / quality | 0 | unchanged | same | same | same | same | 0 |
Paths, arcs and cells are equal in both arms on all 6 (as the rule says). Fixture total: quads 1,372 -> 1,462
(+6.6 %), folded quads 30 -> 45. Missing quad edges along held lines: 0 in both arms.

## Checked [C]
- The ends that were not whole are the ones the switch made critical: critical nodes rise by exactly
  `tmesh_coned_line_ends` on each solve (+4, +6, +4, +2), and step Z's own line Z2 (c), "every critical node is at
  its vertex and its place" (`tmesh_zero.z2_places`, code apart from `lines_followed.py`'s whole-point test),
  holds on 6 of 6 in B. Two codes agree that the ends sit on whole points.

## Inferred [I]
- On two solves (t500 u2, 0.03 u0) the whole numbers are identical in both arms, yet the ends were not whole in
  A: there the stub came from step Z, which does not pin a node that is not critical and moved it off its whole
  place. On the other two the quantizer had to refuse moves that put an end on another critical point or line
  (refused-invalid 68 -> 105, 263 -> 368) and settled higher: the extra quads and the energy are that price.
- Z1 recovering on t150 u2 is probably the pinned end keeping the held piece step Z used to lose; not checked.

## What this means for Kajetan's rule
On the fixtures the switch makes no real mesh unusable and does not break the numbers-are-a-mesh condition, so by
his rule it is a go, pending the whole sets. The price he should weigh: on half the affected solves +16 % to
+29 % quads and up to 12x the quantizer's energy, with folded quads (before O) up from 18 to 33 on those two.

## What would falsify this
- A whole-set run (coordinator) with a solve that is a mesh, unstuck, X1-good or quantized in A and not in B, or
  an end at a T-mesh node not whole in B.
- `primitives` differing between arms: the six fixtures have no reduced end, so they were not made again here.

## Blade
Pending: the coordinator's whole-set thread runs the blade in arm B (exact input, sha256 b9f8cd4d..., matches
the run). Its result is not part of this note.

## What I did not re-check
- Whole sets, replicates, blade (pending, above); `primitives` fixtures in arm B (need bpy; equal by construction [I]).
- The product's final quad output (`out.obj`) and its folds, only the research slice.
- Whether the energy rise matters for real meshes beyond the counts above.
