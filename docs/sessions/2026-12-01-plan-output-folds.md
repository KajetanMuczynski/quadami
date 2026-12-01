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

## Addendum: step 2, written after step 1 was read and before its runs
Step 1 read (gate passed: 36 of 36 outputs identical, island sums equal the report): on Dragon_Flail the folded faces
are there in the raw extraction (2,603 over the 12 runs) and every later stage lowers them on balance (smoothed
1,501, projected 1,362, final 1,151). H1 by the plan's rule; my guess H4 was wrong. Also read, from the reference
output and dumps (plain inputs): at 20,000 all 64 folded faces lie within a quad edge of a sharp, marked or border
edge, half are bent by more than 90 degrees, 67 % sit on a crease that is held on a map line (28 % of all faces do).
And over the four existing arms the bad map triangles after the untangler do not order the output's folded faces
(18,002 -> 1,151; 7,067 -> 1,158; 12,486 -> 869; 6,411 -> 826).

New switches, off by default: `fold_ledger_dump=<prefix>` (meshes of the main steps), `untangle_whole=1` (the
untangler after rounding over the whole island).
Runs: Dragon_Flail only (`--only blend_dragon_flail`), plain + 5 replicates, fold fallback off, ledger on.
- P1 (dump, plain input, both targets): of the folded faces of the RAW extraction, 70 % or more lie within one
  quad edge of a bad triangle of the map after the untangler. FAIL under 40 %. Passing says the raw folds are
  map damage; failing says they come from somewhere else (geometry of creases, thin parts) and the map is fine there.
- P2 (ledger on the three earlier arms): the raw count orders the arms as the final count does
  (reference and `acute_borders` high, wedge release and control low). FAIL if `acute_borders` is low at raw.
- Interventions on the map after rounding, each against the reference's 1,151 folded faces:
  a) `cover_lattice=cones` + `continuous_stiffen=5` (better rounding, as on the blade),
  b) `untangle_whole=1` + `untangle_patience=60` + `untangle_iterations=300` (stronger repair after rounding),
  c) a + b + `acute_borders=1`.
  The folds are DECIDED BY THE MAP AFTER ROUNDING if a or b lowers the final count by 30 % or more (806 or fewer).
  They are NOT if all three stay within 20 % (921 or more) although P1 passed: then the map's bad triangles and the
  folded quads only share a place, and the cause is in how quads are placed at held creases.
