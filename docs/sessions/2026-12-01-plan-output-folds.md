# 2026-12-01 · Claude (cloud thread) · PLAN: at which step do Dragon_Flail's folded faces appear?
- Written and committed before any run. Follows `2026-12-01-results-models.md`: fixing the map before rounding left
  Dragon_Flail's folded faces where they were (1,151 -> 1,158), while letting held edges go anywhere lowered them
  (869, 826).
- Asked (Kajetan): run for this and decide definitely what happens there.

## Step 1: a ledger (measurement only)
`--experiment fold_ledger=1` counts folded faces and folded-or-twisted faces of each island after every step between
the map and the island's final mesh, with the tests the report uses:
raw extraction -> holes fixed -> topology repaired -> smoothed on the triangle mesh -> each of the eleven clean-up
passes -> (both finishes: with and without crease slides) -> before and after projection onto the input -> after
the relax and crease snap -> final (after the choice between the two finishes).
- Runs: `blend`, plain + 5 replicates, fold fallback off (the reference arm's arguments plus the switch).
- Gate: outputs byte-identical to the reference arm `2fdc91bbf1ee+47064230`; a `fold_ledger` and a `fold_final`
  record for every island with output; the sum of `fold_final` folded faces over the islands within 5 % of the
  report's `folded_faces` (the report counts after the islands are merged).

## Hypotheses, one per step, and how the ledger decides
- H1 raw: the folded faces are already in the extracted quads (the map after rounding). Then raw is at or above final.
- H2 smoothing on the triangle mesh. H3 the clean-up passes. H4 projection onto the input, relax or crease snap.
- H5 the choice of finish.
A step "is where it happens" when the rise across it is more than half of the final count, summed over Dragon_Flail's
12 runs. If none is, the answer is "several", with shares. Written down now: I expect H4 (the relax's own
`snap_folding` counter is in the hundreds on pCylinder1's main body), and I do not know.

## Step 2 (after step 1, own addendum before its runs)
The same ledger on the arms that changed the folds (`release_wedges=45`, its control, `acute_borders=1`), Dragon_Flail
only, to see which step's count moves with the amount of held edge; then an intervention that switches the
responsible step off or changes it, with a pass and fail line.

## Where this meets earlier results
- 2026-12-01: bad map faces after the untangler are 655 and 2,369 on Dragon_Flail (5,000 and 20,000) against 130
  and 64 folded faces in the output: more at the larger target in the map, fewer in the output. H1 alone does not
  explain that ordering.
