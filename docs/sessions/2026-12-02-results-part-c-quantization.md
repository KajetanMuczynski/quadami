# 2026-12-02 · Claude (cloud thread) · RESULTS: part C quantizes every T-mesh it is given; its own line C3 FAILS on `closed` because the checker is wrong, and the validity rule has a hole on tori without cones
- Plan: `2026-12-02-plan-part-c-quantization.md` (2d3c6b30) and its M2 addendum (dbadf302), both committed before the
  code. Code: ee8b14f8 (quantizer, checker, six built-in cases), 9f155566 (checker changed twice, see C3).
- Runs: blade `f1aa5d60e318+f2ea0b1b` (set `axe`, private), public sets and models `f1aa5d60e318+1695cfb9`
  (`primitives`, `closed`, `blend`). Plain + 5 one-ulp replicates, except the models (once). Each run made once.
- Numbers by `tools/bench/tmesh_check.py` unless a line says otherwise. Measurement only: no output changes.
- Review: a fresh worker asked only to disprove the result; its scripts are in
  `tools/bench/review/2026-12-02-part-c/`, its logs in the workspace (`ar-work/review_part_c`).
- Asked (Kajetan): "perfect, lets move to part C's plan"; on M2 "are we sure that this is the correct call".

## Verdict by the plan's lines
| Set | Cover solves | Quantized | C1 | C2 | C3 | C4 | C5 | C6 | C7 | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| Blade (24 runs) | 24 | 20 (4 not traced: contract of part A not met) | 0 | 0 | 0 | 0 | 0 | 0 of 24 differ | 6,152 paths, 5,226 cells, as part B | PASS |
| `primitives` (204) | 204 | 204 | 0 | 0 | 0 | 0 | 0 | 0 of 204 | 18,912 and 14,450, as part B | PASS |
| `closed` (468) | 468 | 422 (46 not traced) | 0 | 0 | **1 flag in 1 solve** | 0 | 0 | 0 of 468 | 17,874 and 14,152, as part B | **FAIL** |
| Three models (6 runs; not in the pass line) | 288 | 207 (19 held back by M3, 62 not traced) | 0 | 0 | 1 flag in 1 solve | 0 | 0 | not checked against an off arm (none exists); equal to the part B runs, 6 of 6 | 8,252 and 6,695, as part B | reported |
- C8, six built-in cases (`tests/tmesh_quantize_test.cpp`): all pass. [M]
- All of the table is [M]. C6 and C7 were re-run today with the committed checker.

## Line C3: what happened, in order [M]
1. First run on `closed`: 6 flags in 3 solves (all `ellipsoid_0.4_*` at target 150). First run on the models: 2 in 1.
   C3 FAILED on its first run. Blade and `primitives` had 0.
2. Fix round 1, checker only: the walk now keeps the monotony section 5.2 prescribes. No change on the failing solves.
3. Fix round 2, checker only: the walk now follows the paper's rule against moving further from zero unless no
   other edge exists. Left: 1 flag in 1 `closed` solve (`ellipsoid_0.4_0.01/quality-t150/u2`), 1 in the models.
4. Both allowed rounds are used. The line is not changed and no third round is made. **C3 stands as failed.**
- The quantizer was not changed in either round. Negative controls after round 2: all 27 critical-to-critical edges
  set to zero are flagged, all-zero is flagged on 9 of 9 coned solves tried.

## Why C3 fails: the checker, not the numbers
- [M, reviewer] The walk of the remaining flag leaves cone 53, passes three regular nodes that sit on a 6-quarter cone
  (node 41, joined to them by zero edges), goes out to distance 12 and returns to cone 52 on another sheet of that
  cone. My own trace of the same dump shows the same path [M]; that it is a different sheet was my inference, the
  reviewer's mesh below is what confirms it.
- [M, reviewer, second route] Building the quad mesh the numbers imply (`quadcert.py`: every cell as W x H unit
  squares, glued through the T-mesh edges) gives a manifold quad mesh with the surface's Euler number, the cones'
  valences and one vertex per critical point on all 646 quantized solves of the three sets (blade 20, `primitives`
  204, `closed` 422). The flagged solve is a sphere of 152 quads. The three first-run flags: 139, 152 and 252 quads,
  no defect.
- [M, reviewer, third route] Its own zero-distance check (`mycheck.py`): no two critical points together, none on a
  foreign marked line, no zero run, on all 646.
- [M, mine, with the reviewer's `quadcert.py`] The models' flagged solve gives a clean mesh too.
- Cause in one sentence: a path walk on the T-mesh cannot tell the sheets of a cone apart once regular nodes lie
  on that cone, and section 5.2's two rules do not remove every such path. 96 of the 422 `closed` solves have a cone
  of 6 quarters or more [M].
- The plan said the two validity tests "must be the same" and named their disagreement as what would falsify the
  plan. They disagree. The evidence is that the path walker (C3's instrument) is the wrong one.

## How good the checker is as an instrument [M, reviewer, `fuzz2.py`, `hunt_misses.py`]
- 22,053 states made by subtracting one circuit from a result: 4,554 invalid by the reviewer's check. The revised
  checker misses 1 of them (a critical point on a foreign marked line) and flags 16 valid ones. The quantizer's own
  test (transcribed) and the mesh certificate agree with the reviewer on all of them.
- All-zero passes the checker on the 133 `closed` solves that are tori without cones, and 61 collapsed torus states
  pass. So C3 is weak in both directions; C1, C2, C4 are plain arithmetic and were recounted by the reviewer: 0.

## A hole in the validity rule (found by the reviewer) [M]
- A torus without cones has one added start point, 5 nodes, 8 edges, 3 cells in all 133 solves, and no closed
  straight loop through the start point, because the two loops close with a shear. So rule M1 never applies.
- On that T-mesh x = [1,170,0,0,1,170,0,0] (a whole period at zero, 0 quads) passes the quantizer's test and both
  checker versions. With the short period scaled to 0.39 cells the transcribed solver ends there, "valid".
- A random descent keeping only accepted steps reaches a state with no face on 6 solves, all tori without cones;
  on none of 289 coned `closed` solves, 204 `primitives`, 20 blade solves. The reviewer could not build a hole
  with cones.
- No result of the runs is affected (all 133 tori came out as meshes). The paper has no rule here either, since it
  has no critical point on such a piece. The built-in torus case of C8 is unsheared, so it could not see this.

## Where the code departs from the paper beyond M1-M4 [C, reviewer; lines in `tmeshquantizer.cpp`]
1. 533-589: the zero region is collected cell by cell, not by a path search (stated in plan step 8).
2. 587: more than one critical junction at the point inside one cell is invalid. Not stated in the plan.
3. 105-117, 284-292: a two-armed node with one critical arm is kept (479 on the blade, 356 on `closed`: the ends of
   held lines that have a cone), so an edge of the paper is two pieces here and the energy and eta count pieces.
   In 10 cases both pieces are 0 while their ideals sum to more than 0.5.
4. 485-492: candidates in one list by (weight, edge, sign); the paper breaks a tie towards subtraction.
5. 504: a margin of 1e-12 on "the energy went down"; the energy is tested before validity (same outcome).
6. 578: a critical edge at the point is allowed when the start lies on that edge's whole line; corners of held
   lines are critical (plan step 2).
7. 399-414: half-paths from border to border may give entries above 2 [I, not measured].
Weights, stage I, graph D and validity on additions match the paper. [C, reviewer]

## The quantizer is what the numbers say it is [M, reviewer]
- A Python transcription replays the stage I numbers, the final numbers and the kept/refused counters exactly on
  20 + 204 + 422 solves. Implied quads and ideal quads recounted on all 646, both energies on 9: equal.

## Quality numbers (reported, not lines) [M]
| Set | Edges | At zero | Stage I steps | Stage II kept | Refused as invalid | Time, all solves | Implied quads / map area, lowest median highest |
|---|---|---|---|---|---|---|---|
| Blade | 14,007 | 2,374 | 2,000 | 1,333 | 37,839 | 10.6 s | t692 1.16 1.25 1.30; t1385 1.00 1.05 1.19; t2770 0.98 1.03 1.04; t5541 0.95 0.98 1.03 |
| `primitives` | 38,374 | 6,153 | 5,844 | 12,243 | 1,321 | 12.2 s | t1000 0.91 0.98 1.15; t5000 0.90 1.00 1.08 |
| `closed` | 37,575 | 7,749 | 7,309 | 22,444 | 51,363 | 6.1 s | t150 0.73 to 2.96; t500 0.83 to 2.78; t2000 0.91 to 1.13; medians 0.99 to 1.11 |
| Models | 16,118 | 4,127 | 2,954 | 3,531 | 12,612 | 2.2 s | t5000 0.60 1.07 3.51; t20000 0.32 1.01 1.90 |
- Sum of (x/ideal - 1)^2 after stage I -> after stage II: 2.7e7 -> 6.5e5 (blade), 1.6e9 -> 1.1e4 (`primitives`),
  2.0e10 -> 6.5e7 (`closed`), 1.7e8 -> 2.8e7 (models).
- M2 as revised (bar the edge, search again): the first strip was refused 8,365 times on the blade and another was
  found 7,731 times; 728 and 722 (`primitives`); 13,498 and 10,710 (`closed`); 3,339 and 2,233 (models). The paper
  calls this case rare; on these T-meshes it is the usual case. Without the revision those steps would be lost.
- Closed straight loops: 0 (blade), 108 (`primitives`), 18 (`closed`), 157 (models); shorter than 3: 0, 0, 0, 1.
- Slowest solve 2.3 s. The cap of M4 was never near (at most 0.20 of it, reviewer).

## What this means
- [M] The quantizer returns whole numbers that describe a real quad layout on every T-mesh part B hands it in the
  three sets: 646 of 646, by a construction that shares no code with it.
- [M] The plan's verdict for `closed` is FAIL, and it stays FAIL: the line was mine and its instrument is unsound.
- [M] The validity rule is incomplete for pieces without cones (tori): nothing keeps a period from going to zero.
- [I] Part C is usable as the input of part D on coned pieces. On cone-free pieces it needs one more rule first.
- Nothing here says anything about folded faces: no output changed (C6).

## What the next plan has to decide (not done, no code)
- The check of validity for part D: the mesh certificate (it is also part D's first step) in place of the path
  walk. This is a new line for a new plan, not a repair of C3.
- A rule for pieces without cones: every loop that is not contractible keeps length 1 or more (the reviewer's
  test T is one form of it).
- Whether a held line's end with a cone should stop splitting an edge in two (item 3 above).

## What would falsify this
- A quantized solve of the three sets whose implied mesh, built by other code again, is not a manifold quad mesh
  with the right cones. One such solve falsifies the main claim.
- A coned T-mesh on which accepted steps lead to a zero-area or pinched state (the reviewer searched 513 and found none).
- The binary giving other numbers than the transcription on a new set.

## What I did not re-check
- I read the header and the border part of `quadcert.py`, not its whole logic, and none of `mycheck.py`. The review
  itself was not reviewed.
- With `quadcert.py` on the models (my run, not the reviewer's): 10 of 207 solves are flagged for the valence of a
  border vertex. In the three I looked at, a regular border node sits on a border corner of three quarters through
  a zero edge. [I] That is allowed and the certificate's expectation is what is off there; not verified.
- The models were not reviewed at all. C6 on the models has no off arm. The M2 counters were not recounted.
- The reviewer did not run the binary (transcription only), did not check C6, C8, the tracer, or the paper's appendix.
- The 4 blade solves and 46 `closed` solves that part A's contract keeps out are not quantized and not judged.
- Item 7 of the departures is inferred from the code, not measured.
