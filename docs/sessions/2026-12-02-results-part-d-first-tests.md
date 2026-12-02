# 2026-12-02 · Claude (cloud thread) · RESULTS: part D, first tests: arcs onto mesh edges (two ways) and one map per cell hold on 646 solves; the step rule hardly matters
- Plan: `2026-12-02-plan-part-d-realization.md` with addenda 1 to 5. Addenda 1 to 3 were committed before any code;
  addendum 4 was written before the P6 code and committed with it; addendum 5 before its runs.
- Asked (Kajetan): "Run the tests for both things and lets see what happens, I want concrete results, measured, not
  guessed or overestimated"; later "I want to run it on the public sets as well, I want full confirmation that this
  is the correct and stable route"; and whether the two embeddings can be mixed.
- Code: 21dfb4a4 (tracer's geometry dump, `--experiment=tmesh_geometry=1`), 344e05af (`tools/bench/tmesh_embed.py`),
  ee2726bf (`tools/bench/tmesh_cellmap.py`, three keep-valid step rules in `untangler.cpp`,
  `tools/bench/bench/untangle_steps.cpp`), 38576892 (mixed arms, `tools/bench/untangle_steps.py`).
- Runs: blade `7d1b6062a7c5+e9f4d5ca` (set `axe`, private), `primitives` `7d1b6062a7c5+e4f180e8`, `closed`
  `c8f36b10f274+e4f180e8` (a later build: the repair class had its new option by then; default path unchanged).
  Plain + 5 replicates. Every `out.obj` is byte-identical to the part C runs (24, 204 and 468 files): nothing of
  this is wired into the output.
- What this is and is not: steps E and T are a reference in Python, on the numbers after stage I (every edge 1 or
  more, so no cell of zero size; about twice the wanted quads). No mesh is extracted. Stage 0, step Z, assembly,
  the full optimisation and line F are not built. Nothing here is about folded faces.

## Step E, line E1 (rule P1): both arms hold everywhere [M]
| Set | Solves | Arm | E1 | Triangles before -> after | Inserted vertices (left) | Smallest angle under 1 deg | under 0.1 deg | Smallest area / mean |
|---|---|---|---|---|---|---|---|---|
| Blade | 20 | split | holds 20 of 20 | 238,202 -> 385,906 (1.62x) | 73,852 | 3,928 | 346 | 5.0e-12 |
| | | snap | holds 20 of 20 | 238,202 -> 260,064 (1.09x) | 10,931 | 827 | 52 | 5.0e-07 |
| `primitives` | 204 | split | holds 204 of 204 | 2,879,938 -> 3,841,458 (1.33x) | 480,790 | 24,744 | 2,725 | 1.1e-11 |
| | | snap | holds 204 of 204 | 2,879,938 -> 2,917,562 (1.01x) | 18,842 | 1,134 | 118 | 5.5e-06 |
| `closed` | 422 | split | holds 422 of 422 | 1,484,580 -> 2,342,488 (1.58x) | 428,954 | 22,976 | 2,224 | 2.7e-12 |
| | | snap | holds 422 of 422 | 1,484,580 -> 1,550,598 (1.04x) | 33,009 | 2,592 | 240 | 2.7e-08 |
- Input meshes: 0, 21 and 171 triangles under 1 degree. So nearly every thin triangle comes from the embedding.
- Snap removed 85 %, 96 % and 92 % of the inserted vertices. Largest move 2.4, 3.1 and 7.0 mean edge lengths.
  What stayed, all three sets: 41,248 would have landed on another arc, 5,628 would have merged two nodes, 14,294
  had no edge to the target any more, 1,404 would have turned a triangle over or flat, 208 failed the link test.
- The checker, on one blade solve: unsplit mesh with the split mesh's arcs fails; 40 trials each of an arc edge
  untagged, an arc edge given to another arc, a node moved, a face dropped: fired 40 of 40 each. [M]

## Step T, line T1 (rules P3, P4, P5): no triangle of area <= 0, both arms, everywhere [M, floating point]
| Set | Solves | Arm | T1 | Triangles mapped | Not positive | Under 1e-12 cells | Smallest area (cells) | Edges split by P4 | Quads against the quantizer's |
|---|---|---|---|---|---|---|---|---|---|
| Blade | 20 | split | holds 20 of 20 | 385,906 | 0 | 0 | 6.5e-10 | 0 | 118,772, equal on 20 |
| | | snap | holds 20 of 20 | 267,598 | 0 | 0 | 6.4e-08 | 3,767 | equal on 20 |
| `primitives` | 204 | split | holds 204 of 204 | 3,841,458 | 0 | 0 | 2.0e-10 | 0 | 308,821, equal on 204 |
| | | snap | holds 204 of 204 | 2,975,480 | 0 | 0 | 2.6e-07 | 28,959 | equal on 204 |
| `closed` | 422 | split | holds 422 of 422 | 2,342,488 | 0 | 3 | 1.7e-14 | 0 | 200,914, equal on 422 |
| | | snap | holds 422 of 422 | 1,600,554 | 0 | 0 | 9.3e-09 | 24,978 | equal on 422 |
- The quad counts are the "after stage I" counts of the part C results (118,772, 308,821, 200,914). [M]
- The split arm never needs rule P4; the snap arm needs it on every set.
- Caveat: the Tutte solve is floating point. The 3 triangles under 1e-12 on `closed` (split) are positive as
  computed, but a sign at 1.7e-14 is not to be trusted; the C++ step needs the exact predicate, as planned.

## P6, the step rules, with the C++ repair class from those starts [M]
Borders of cells held, inner vertices free, eps 1e-10, 300 rounds at most (addendum 4). 646 solves x 2 arms x 3
rules; 2 `closed` solves have no inner vertex in one arm and are left out of the ratios.
| Set | Flipped at the end | Kept steps under 0.01 | Largest spread of the end energy between rules | Rounds, split: R / H1 / H0 | Rounds, snap: R / H1 / H0 |
|---|---|---|---|---|---|
| Blade (20) | 0 | 0 | 0.02 % | 288 / 356 / 356 | 236 / 248 / 247 |
| `primitives` (204) | 0 | 0 | 0.05 % | 4,043 / 4,661 / 4,661 | 3,052 / 3,164 / 3,164 |
| `closed` (420) | 0 | 0 | 0.65 % (over 0.1 % on 2 of 840) | 8,873 / 9,716 / 9,720 | 6,728 / 6,859 / 6,864 |
- No run ended above its start, every run was ended by the class's own stop rule, none reached 300 rounds.
- R (first-inversion bound) takes 10 % fewer rounds than halving on split (13,204 against 14,733) and 2.5 % fewer on
  snap (10,016 against 10,271). H0 and H1 are the same to within 5 rounds: Armijo's condition almost never bites.
- The stall I warned of (tiny valid steps from a Tutte start) did not occur in 3,876 runs. Smallest determinant at
  a start: 4.6e-05 (blade), 1.7e-05 (`primitives`), 6.0e-06 (`closed`).
- Reading: on this test the choice of step rule does not change the result. Halving was not a problem. R is kept
  for the C++ step because it never tries an invalid step and costs fewer rounds, not because halving failed.

## Snap against split in distortion, borders held [M]
| Set | Snap / split energy at the end: lowest, median, highest | Snap higher in | Drop of the energy in the run, median: split, snap |
|---|---|---|---|
| Blade | 1.11, 1.20, 5.32 | 20 of 20 | 5.7 %, 3.6 % |
| `primitives` | 0.98, 1.06, 1.32 | 180 of 204 | 25.3 %, 25.2 % |
| `closed` | 0.70, 1.14, 2.01 | 341 of 420 | 14.6 %, 12.1 % |
- Correction of what I told Kajetan during the runs: "52 % higher at the start, 57 % at the end" are the sums over
  the 20 blade solves (474,734 -> 452,382 against 311,402 -> 288,973) and are carried by a few solves (one at 5.3
  times). The median blade solve is 20 % higher.
- A floor for context, blade: any map of this layout has energy at least 249,370 (area 53,326 cells, 118,772
  quads; energy per unit area is at least 2 + d + 1/d at mean determinant d). Split ends at 1.16 times the floor,
  snap at 1.81 times. [C, my arithmetic]

## Mixed arms (addendum 5), blade, rule R [M]
| Arm | E1 | T1 | Triangles | Under 1 deg | Energy start -> end |
|---|---|---|---|---|---|
| split | holds | holds | 385,906 | 3,928 | 311,402 -> 288,973 |
| mix-10 (collapse only within 10 % of the host edge) | holds | holds | 362,702 | 1,395 | 308,808 -> 289,650 |
| mix-25 | holds | holds | 330,736 | 1,347 | 314,132 -> 297,617 |
| snap | holds | holds | 260,064 | 827 | 474,734 -> 452,382 |
- mix-10 removes 64 % of split's thin triangles at 0.2 % more energy; mix-25 66 % at 3 % more; snap 79 % at 57 %
  more. One set, one look, no line: a dial between the arms exists and its cheap end already takes most slivers.
- Not tried: rule P3 by the place along the traced line, and borders free to move (the full step O).

## A check of my own explanation [M]
I had said the P6 runs end early "because the cells' borders are held". With the stop share at 1e-9 instead of
1e-3 the blade runs take 1,555 to 1,741 rounds (summed over the 20 solves, by arm and rule) instead of 236 to 356 and end at 288,965 (split) and 452,305 (snap)
against 288,973 and 452,382: 0.003 % and 0.02 % lower. So the stop rule was not the limit; the runs had reached
the minimum of the problem they were given. That this minimum is set by the held borders remains inferred [I]:
it is not measured until the borders can move.

## What follows [I unless marked]
- [M] Steps E and T do what the paper says they do on every solve of the three sets, for both embeddings, on a
  layout without zero cells: 11.4 million mapped triangles, none flipped.
- Step E is no longer a risk. The choice between split, snap and a mix is a quality question, to be decided on
  line F as addendum 2 fixed, with mix-10 a third candidate.
- The step rule is no longer a risk for the test's setting. The open risks have moved to what is not built: step Z
  (zero cells; 2,374 of 14,007 edges are zero on the blade's final numbers), the assembly, the full optimisation
  with moving borders, and extraction.
- "Correct and stable route" is not confirmed by this. What is confirmed is two of its six steps, on stage-I numbers.

## What would falsify this
- A solve of the three sets on which another implementation finds an arc off the mesh edges, a face in two cells,
  or a mapped triangle of area <= 0.
- The cells' maps failing to fit together (a jump across an arc that is not a quarter turn and a whole-number
  shift, or a wrong angle sum at a vertex).
- A start from which rule H0, H1 or R ends with a flipped triangle or stalls.

## What I did not re-check
- The reviewer's report is below; what it did not check is listed there.
- "Strictly positive" is floating point throughout; no exact predicate was run on the maps.
- The energy floor is my arithmetic, not a run.
- The three models were not run. Line F was not run. The final (stage II) numbers were not used anywhere.
- The mixed arms were run on the blade only.

## The reviewer's verdict (fresh worker, own scripts in `tools/bench/review/2026-12-02-part-d/`)
- A, step E: STANDS. [M, reviewer] 646 solves x 2 arms, 0 failures by its own test: arcs simple paths meeting only
  at nodes; every cell a disc whose border equals a tracer cell's in cyclic order and direction; every piece inside
  its original face (off its plane by at most 7e-14), positively oriented, areas adding up. The blade's counts
  reproduced exactly.
- B, step T: STANDS, including what I had not tested. [M, reviewer] On 646 x 2: across every arc edge the two cells'
  images are axis-parallel, equally long, a quarter turn apart with a shift whole to 2.9e-14; angle sums are right
  at every vertex to 9.4e-10 degrees (quarters x 90 at cones, 360 elsewhere); critical nodes within 1.1e-14 of
  whole points; every embedded triangle in exactly one cell; quads equal. So the cells' maps do fit together
  into an integer-grid map with the right cones.
  - Its first rule for border nodes flagged 192 on `primitives`; after reading the tracer it corrected the rule
    (an open fan spans last minus first ordinal) and all 192 are 180 degrees. Corrected after seeing the result.
  - The 3 tiny triangles are one place (`ellipsoid_0.15_0.1/fast-t2000`, u1, u4, u5, cell 10): a corner triangle
    with all corners on the border, so its area comes from where rule P3 puts border vertices, not from the solve.
    A refined solve confirms the sign. [I, reviewer] Nothing in the code guards against a border step of zero;
    the smallest seen is 2.1e-8.
- C, P6 on the blade: WEAKENED. [M, reviewer] All 120 lines reproduced with its own driver, energy and count of
  flipped triangles (0 everywhere). Against my wording: the end energies agree within 0.021 %, not 0.02 %; the
  "52 %" is one solve (`t5541/u3`, 4.97 times, 71 % of the gap) and the median is +17.8 % (I had already corrected
  this to the median above); `firstInversion` was never too large on 524 real steps, but against exact arithmetic it
  is too large when the start determinant is under 1e-12 of |J|^2 and returns infinity at overflow sizes and for
  NaN. No effect here (smallest determinant 4.6e-5, and every trial is tested again), but it is a defect.
- D, "because the borders are held": WEAKENED, and now measured. Not the stop rule and not eps (1e-6 and 1e-14
  give the same end state). With border vertices that are no nodes sliding along their arcs: split falls 11.0 %
  instead of 7.2 %, snap 35.2 % instead of 4.7 %, no flipped triangle, and snap ends 11 % above split. A bound:
  with the cells' sizes held the energy cannot fall more than 16.8 % (split) or 45.5 % (snap). So held borders are
  the main limit for snap and a minor one for split, where 83 % of the start energy is fixed by the whole numbers.
  The sliding end state passed the grid-map test on 3 of the 20 solves it was run on; the other 17 were not tested.
  Rounds per run are 8 to 24, not 8 to 20.
- Holes in my `tmesh_embed.check()` [M, reviewer, by deliberate damage; no instance in the data]: it passes one
  turned-over triangle in the split arm, and a cell whose border arcs come in another cyclic order. The reviewer's
  own test covers both and found none.
- Not checked by the reviewer: whether split-arm arcs lie on the traced segments geometrically; loop arcs and zero
  cells (none occur); the P6 end states on the public sets (only their arithmetic); the stage-II numbers; the
  mixed arms; the C++ dumps themselves; replicates beyond u0 to u5.

## What changes after the review
- [M] Snap against split is closer than my table says once borders may slide: 11 % apart on the blade, not 20 %.
  The choice between split, mix and snap stays open until line F.
- To fix before the C++ steps rely on them: `firstInversion`'s edge cases; a guard for a zero step along a border
  in rule P3; the two holes in `check()`.

## The fix list, done (asked: "And fix the stuff on the list, thats obvious here")
- `firstInversion`: now `Untangler::firstZeroOfDeterminant`, with each coefficient of the quadratic lowered by a
  bound on its rounding error, 0 for a start it cannot vouch for and for values that are not finite, and a test
  (`tests/untangler_step_test.cpp`). See the second review below: its first version was still wrong.
- Rule P3's guard: a border chain with a step of length 0 on the surface is spaced evenly by count; counted.
- `tmesh_embed.check()`: every triangle must face the way its original face does; a cell's border arcs are
  compared in cyclic order. The first reviewer's two kinds of damage are now caught on both arms. [M]

## A second review, of the first reviewer (asked: "Run a reviewer reviewing the current reviewers code")
Scripts in `tools/bench/review/2026-12-02-part-d-second/`. Its verdicts are about the first reviewer's work.
- `gridcheck.py` (steps E and T): SOUND WITH GAPS. [C, second reviewer] every verdict is its own code, no empty
  loops, no swallowed errors, every arc edge and both arms covered. [M] twelve kinds of damage on 4 solves x 2
  arms: flips, a shift by 0.3, a whole-number shift, mirrors, exchanged cells, untagged arc edges, turned-over
  triangles: caught every time. Not caught: a quarter turn of a square cell about its own centre and a border
  vertex slid along the mesh's border without a flip (both leave a valid map); a critical node moved by 1e-10
  (its tolerance is 1e-9); a wrong number of quarters at a border node (its border rule was corrected in a side
  script, `gridcheck.py` itself still fails those 192 nodes, and the corrected rule no longer reads that field).
  So border nodes of open meshes are the least tested place.
- `c_verify.py` (P6): SOUND. Start energy recomputed a third time, equal; 0 flipped by exact sign.
- The fuzz reference: SOUND; and my rewritten function: claim DISPROVED. [M, second reviewer] 1,273 values above
  the true first zero and 51 infinities with a zero present in 36,895 cases, all with entries below about 1e-77
  (none from 1e-76 to 1e76); cause, inferred: a square underflows. No run was affected (entries are near 1).
  - Corrected in 673bd63e: both inputs are scaled by an exact power of two to a largest entry near 1, and each
    coefficient is lowered by a little more to cover what underflow is left. [M, my run of the second reviewer's
    own scripts, not the reviewer's] 0 violations in 37,122 cases (two seeds) and 0 in 39,000 cases of its scan
    over sizes from 1e-150 to 1e150.
- The sliding result (`d_floor.py`): SOUND WITH GAPS. The bound's arithmetic is right. "35.2 %" and "45.5 %" are
  one solve (`t5541/u3` holds 30.5 % of snap's start energy); per solve the median drop is 14.2 % with sliding
  against 3.6 % without. "Snap ends 11 % above split" holds per solve (8.5 to 14.8 %). "No nodes move" is not
  quite so: tracer nodes the quantizer does not know slide too. Direction supported, size not.
- Not checked by the second reviewer: the 646-solve runs themselves; the public sets' P6 end states; 15 of the 20
  sliding end states; `tests/untangler_step_test.cpp`.

## Everything again with the fixed code [M]
- Step E with the stronger checker (orientation, cyclic order): 0 failures on 20, 204 and 422 solves, both arms.
  Triangle counts, thin triangles and what stayed unsnapped are the same as in the tables above.
- Step T with the border guard: T1 holds on 20, 204 and 422 solves, both arms; the same 11,413,484 triangles,
  none of area <= 0; the same smallest areas. The guard was triggered 0 times.
- P6 with the first corrected bound, 3,876 runs: 3,871 identical in every field but time; 5 runs of rule R on
  `closed` end at an energy that differs by at most 7.5e-8 of itself. 0 flipped, 0 kept steps under 0.01, the
  same number of rounds for rule R (524, 7,095, 15,616). With the final function (scaled inputs) the blade's 120
  runs are identical to those.
- One slip in this round: the first re-run of P6 started before its driver was compiled and was thrown away; no
  number of it is used.

## What I did not re-check, added
- The second reviewer's findings about `gridcheck.py` were not acted on (they are about the first reviewer's
  code, kept as a record). The weaker test at border nodes of open meshes is therefore still the state.
- The corrected bound was fuzzed by me with the second reviewer's scripts, not by a fresh worker.
- The mixed arms were not run again with the fixed code, and still on the blade only.
