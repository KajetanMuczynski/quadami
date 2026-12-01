# 2026-12-01 · Claude (cloud thread) · PLAN: the three things the whole-island repair leaves, and milestone 1 on the models
- Written and committed before reading any of these runs. (The run of the models was started while this was being
  written; nothing of it was read.) Follows `2026-12-01-repair-leftovers-and-review.md`.
- Asked (Kajetan): apply the review's fixes I agree with; go into why each of the three leftovers happens.

## Found before any run (analysis of two dumps, blade at 692 and 2,770) [M]
The face the constraints force flat is, in both dumps, a sliver triangle (141.6 and 147.2 degrees at one corner)
with two feature edges meeting at that corner: the marked line bends by 38 and 33 degrees inside the triangle, both
edges are put on the same isoline, so all three vertices get one coordinate.

## Arms (blade `axe`, fold fallback off, plain + 5 replicates, `continuous_repair=1` in each; read with
`repair_summary.py`, reference the milestone 1 arm `2fdc91bbf1ee+47064230`)
1. `split_bend_faces=1`: the third edge of every triangle with two feature edges is split at its middle.
   - PASS: no face degenerate by the constraints left in any blade run (reference 12) and the 7 runs that had only
     that face become clean. FAIL: 6 or more such faces left. Also run on `closed` (reference 49): pass at 5 or fewer.
2. `untangle_patience=60` with `untangle_iterations=300` (reference 10 and 60).
   - Question: did the untangler give up too early in the 5 runs at 692 that keep 2 or 3 flipped faces?
   - PASS (it gave up too early): all 5 reach 0 flipped faces. FAIL (something else holds them): 3 or more of the 5
     keep a flipped face. No other target may get worse.
3. `continuous_stiffen=5` (factor 4 per round): the 2009 paper's local stiffening in its simplest form, on the
   relaxed cover; the rounding then runs on the stiffened system, so this arm changes the output.
   - Question: are the cones one turn short a compromise the least squares can be weighted out of?
   - PASS: cones wound wrong in the relaxed cover, before any untangler, fall by 80 % or more (reference 367, so 73
     or fewer). FAIL: fall under 50 % (184 or more).
   - Reported with it, as the review's "repair the input, then round greedily" test: folded faces by
     `run_summary.py` (reference 278) and line length followed by `line_coverage.py` (reference 83 %). If folded
     faces are 50 or fewer with line length at 80 % or more, tracing and quantization are not justified by the blade.
   - Same arm with `cover_lattice=cones` (references 72 and 89 %).
4. Milestone 1 as it is on the three models (`blend`: Dragon_Flail, pCylinder1, sword_piece_2; 5,000 and 20,000).
   No threshold; expectation written here: more left than on the blade, because their folds do not follow the lines.

## Gates
- Every solve has the `repaired_whole_*` keys. Arm 1: `bend_faces_split` > 0 in the runs that had a forced-flat
  face. Arm 3: `stiffen_rounds` > 0 in the runs with bad faces.
- Smallest triangle of the repaired map is reported for every arm (`repaired_whole_untangle_min_det_after`), as the
  review asked; no threshold yet.

## Where this meets earlier results
- 2013 paper, table 1: stiffening clears fine targets and fails at coarse ones. The blade's 692 runs are the coarse end.
- 2026-12-01 morning: collapsed cones were not explained by the nearest cone, constrained edges or fan size.

## What would falsify a pass
Arm 1: the same count of forced-flat faces from the dumped map (zero-area triangles), not the untangler's flag.
Arm 3: the fall coming from the cones moving (other cone counts), checked by `continuous_cones`.

## Addendum, written after arms 1 to 3 on the blade were read and before the runs below
Read so far: arm 1 and arm 2 pass on the blade, arm 3 passes its own line (367 -> 25 cones wound wrong) and lands at
52 folded faces with `cones` (the review's line is 50); every run used all 5 stiffening rounds and still had bad faces.
- `closed` with `split_bend_faces=1`, `untangle_patience=60`, `untangle_iterations=300`: arm 1's line for `closed`
  (5 or fewer forced-flat faces, reference 49), and clean runs against 404 of 468.
- Blade, `continuous_stiffen=10` with `cones`: the same lines as arm 3. This is a second try at the review's
  threshold of 50; a pass here is weaker evidence than a first-try pass and needs the no-harm sets before any
  conclusion about tracing and quantization.
- Blade, everything together (`split_bend_faces`, patience 60, `continuous_stiffen=10`, `cones`): clean runs after
  the whole-island repair (reference 6, 18 with split and patience), folded faces and line length. No new threshold.
