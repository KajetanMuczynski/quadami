# 2026-12-01 · Claude (cloud thread) · PLAN: a quad floor for parts thinner than a quad
- Written and committed before any run of it. Follows `2026-12-01-results-output-folds.md`: 623 of Dragon_Flail's
  1,151 folded faces are on ten chain links whose folded share falls with the quads they get (42: 27 %, 53: 23 %,
  66: 9 %, 104: 3 %, 250: 0 %); a blanket floor of 250 clears them and breaks the other small parts (48 -> 497).
- Asked (Kajetan): the thin-part floor first, then step 3; pass and fail lines beforehand, failures reported as
  failures, results and reasons listed.

## The switch
`thin_floor=<quads across>`. The pipeline already measures, per island, the area thinner than one quad and the
factor by which the quad count would have to grow for one quad to fit across (`measureThinParts`, report only).
With the switch an island with at least half its area thin has its quad count multiplied by the median of that
factor times across squared, at most 8 times, and is remeshed at the finer size before its first solve. Islands
under half thin are not touched. Off by default.
- Why this and not a number of quads: the floor of 250 broke parts that are small but not thin.
- Why "half its area": written down now, not tuned. The rings are 89 to 95 % thin.
- Primary value, fixed now: `thin_floor=1` (one quad across the thin part, about three around a round tube).
  Secondary, reported: 1.5.

## Runs
1. Dragon_Flail, 12 runs, fold fallback off, ledger on, both values. Reference: the ledger arm of this evening
   (1,151 folded; rings 623; 150,264 faces; 0 non-quads).
2. The three models (`blend`, 36 runs) with `thin_floor=1`. Reference `2fdc91bbf1ee+47064230`.
3. No harm, `thin_floor=1`, default settings otherwise, plain + 5 replicates: blade (`axe`), `closed` (has thin
   tori and ellipsoids), `cad`, `primitives`. References: the no-switch arms of build `7f42cf56cfbd`.

## Gate
- All ten rings have `thin_floor_factor` above 1 at 5,000.
- Every island with factor 1 has the same planned quads, final faces and folded faces as in the reference, in
  every Dragon_Flail run (the switch touches only what it says).
- In the no-harm sets, a run in which no island was raised is byte-identical to its reference.

## Pass and fail (Dragon_Flail, `thin_floor=1`)
- PASS, all four: the rings' folded faces at 5,000 fall by 80 % or more (623 -> 125 or fewer); the model's faces
  at 5,000 grow by 15 % or less; non-quads over the 12 runs rise by 10 or fewer; the folded faces outside the rings
  (528) do not rise by more than 10 %.
- FAIL, any of: the rings fall by less than 50 %; the model total falls by less than 25 % (above 863); faces at
  5,000 grow by more than 30 %.
- Between: partly, said as such.
- No-harm sets: PASS if a set's folded faces do not rise by more than 10 % and its non-quads by more than 10 %
  (or 5 faces, whichever is larger). A rise beyond that on any set is reported as harm, with the meshes.

## What I expect, and why (written now)
- The rings' factor is about 2 to 3 (their folds fall off between 66 and 104 quads from 42 to 53), so they land
  near 100 to 150 quads and 3 % or fewer folded. If the factor is under 1.5, the measure does not see what makes
  them fold, and the test fails for that reason.
- `closed`'s thin tori may get much finer and change a lot; I do not know which way.

## Where this meets earlier work
- `island_floor` (earlier research switch) and its comment: parts under 50 quads fold 15 to 50 times more per quad.
- The retry for unhealthy small islands (4 steps of 1.25) is what moved rings between 42 and 104 quads today; it
  stays on, after the floor.

## What would falsify a pass
The rings clean only because the retry now starts higher (their final quad count, not the floor, doing the work):
checked by the folded share against the final quad count, as this evening.

## Addendum: a narrower rule, written after the planned variant failed and before any run of this one
Read: `thin_floor=1` fails (faces +39 % at 5,000, 41 open thin pieces raised for nothing); the rings need about one
and a half quads across (4 folded faces in 8,554 at 149 and more quads). All 41 other raised islands are open; the
ten rings are closed.
New switch: `thin_floor_closed=1` restricts the floor to islands without a border: there a quad has to go round
the thin part, on an open sheet nothing wraps.
THIS RULE WAS CHOSEN AFTER SEEING WHICH ISLANDS FOLD. On Dragon_Flail it selects exactly the ten rings, so a pass
there mostly repeats the quad-count curve already measured and is weak evidence for the rule. The test that counts
is B, on meshes that played no part in choosing it.
A. Dragon_Flail, closed only, `thin_floor=1.5` (primary) and 1.25, 12 runs each.
   - Gate: only the ten rings are raised; every other island-run identical to the reference.
   - PASS: rings 62 or fewer (-90 %), faces at 5,000 +20 % or less, non-quads +10 or fewer, model total 651 or less.
   - FAIL: rings over 311, or faces at 5,000 over +30 %.
B. `closed` (13 meshes; thin tori of 0.03, 0.05 and 0.1 and thin ellipsoids), default settings, `thin_floor=1.5`
   closed only, plain + 5 replicates. Reference `2fdc91bbf1ee+0b4a1de4` (320 folded, 0 non-quads; its outputs are
   the default ones).
   - Gate: runs in which no island is raised are byte-identical to the reference.
   - PASS: over the runs that are raised, folded faces fall by 50 % or more, and the set's non-quads rise by 5 or
     fewer. FAIL: they fall by less than 20 %, or rise. If nothing is raised: no test, said as such.
   - Expectation: I do not know. The thin tori may fold from their map and not from too few quads around.
C. Harm check, same switches: the blade (open, so nothing should be raised: byte-identical to `7f42cf56cfbd`'s
   default arm) and the three models (reported per model: folded faces, non-quads, faces).
