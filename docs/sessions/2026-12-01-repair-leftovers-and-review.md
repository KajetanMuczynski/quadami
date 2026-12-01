# 2026-12-01 · Claude (cloud thread) · What the whole-island repair leaves, and an outside review of the design
- Repos/commits: exp/guide-ring-cycles f9ba5d4a (build 2fdc91bbf1ee). No new code. Read from the records of the
  milestone 1 runs and from two repeated blade runs (plain input, 692 and 5,541) with `winding_dump`.
- Asked (Kajetan): why not 100 %, are we sure of the cause; does the review of the design hold.

## What is left after the whole-island repair [M]
Blade, the 18 runs that are not clean (records of all 18):
- 7 runs (all six at 2,770, one at 692): only the one face the constraints force flat; the untangler solved the rest.
- 6 runs (all at 5,541): no bad triangle at all, one cone one turn short and one regular vertex one turn over.
- 5 runs (692): 2 or 3 flipped faces, each next to a cone one turn short; the untangler stopped at 11 rounds
  (22 to 27 where it solved), which is its patience of 10 rounds without fewer inverted faces.
- All 18 wrongly wound cones are "short" (one turn under what the field asks); `closed`: 27 of 27.
The two dumped runs: every wrongly wound cone is asked 2.5 pi and gets 0.5 pi (3 of 3 at 692, 1 of 1 at 5,541); at
5,541 the regular vertex gets 4 pi.
`closed`, the 64 runs: 49 forced-flat faces, 38 inverted faces left, 10 runs where the result was thrown away
because it had no fewer bad faces; all 32 flipped faces left are next to a wrongly wound vertex.

## Reading [I]
- A cone at 0.5 pi instead of 2.5 pi with every triangle the right way round is a state the untangler cannot leave:
  its energy only sees triangle signs. The 5,541 runs are this.
- Not tested: whether the 692 runs are infeasible spots or the patience; why the solve collapses these cones.

## Outside review of the design (pasted by Kajetan), my position
- Agreed: part D as written (one linear solve) is weaker than the 2015 paper's constrained solve, and my own reading
  notes said so; the gates must also hold line length followed and a smallest triangle area; milestone 1 on
  pCylinder1 and Dragon_Flail; part C's rule 2 and stop rule are unverified until the PDF is read; "closed strip"
  is wrong for open meshes; whether open borders are hard-aligned is not known.
- Not agreed: the borrowed-integers test. The greedy result already is the linear solve with those integers fixed,
  so imposing all of them repeats it, and imposing only cone offsets leaves other integers free. The test that
  separates "bad integers" from "weak solve" is the whole-island untangler after rounding, integers fixed.
- Not agreed: cone separation as evidence against part D; there greedy rounding still chose every other integer.
- "A then greedy rounding" is the right ablation but not free: the rounding solves again from the frames, so the
  repair is lost unless the energy is aimed at the repaired map (same matrix, new right-hand side).

## Order from here
1. Milestone 1 leftovers (forced-flat faces, the cones one turn short) and milestone 1 on the two models.
2. Two ablations: whole-island untangler after rounding; repair then greedy rounding.
3. Only then parts B and C.

## What I did not re-check
- The 2015 paper: the reviewer and I both read it through a summarising fetch.
- The dumps cover 2 of the 18 runs; the "2.5 pi asked" type of the other 16 rests on the records' "short" count.
