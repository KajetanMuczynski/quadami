# 2026-12-02 · Claude (cloud thread) · PLAN: part D, from the whole numbers to a map and a mesh (written before any code)
- Asked (Kajetan): "About the torus rule, look out to not over-rule it, as in too many rules declining legitimate
  runs. And start the plan D planned, as before state me the whole, to catch stuff like M2".
- Standing rules: no ratchet, no running in circles, results and whys all listed, match the paper where it is
  confirmed to work, say what was and was not read.
- Read again today from the PDF text: Campen, Bommes, Kobbelt 2015, section 7 and 7.1 (lines 767-834 of the
  text); Lyon, Campen, Bommes, Kobbelt 2019, section 6 (lines 690-900). Not read: Myles, Pietroni, Zorin 2014
  (both papers lean on it for the guarantee), Colin de Verdière and Lazarus 2005 (system of loops).
- Code read today: `solveQuadCover` around the cone-separation rows (quadparameterizer.cpp 1936-2135, 2228-2275)
  and the solver's interface (mixedintegerleastsquares.h). No code exists yet for this part.

## Change against what I said three hours ago
I recommended building part D after the 2019 paper (re-embed the T-mesh, map each cell). After re-reading both
sections I put the 2015 step first and the 2019 construction second. Reasons:
- The 2015 step is one change to the pipeline we have: the same solver, the same repair, the same extraction,
  only the whole numbers come from the quantization instead of greedy rounding. That is the controlled test of
  the claim this whole line of work rests on ("the choice of whole numbers is the limit").
- It is small: the solver already takes extra rows over paths between cones and is already built twice per
  solve. The 2019 construction is new code throughout (arcs moved onto mesh edges without crossing, three
  operators, mesh splits, one map per cell, then an optimiser that keeps triangles the right way round).
- The 2019 construction changes everything at once. If it came first and failed, we would not know why.
- What the 2015 step lacks is the guarantee. The paper gets its robustness from inequality constraints in
  IPOPT, which we do not have. If the map still has flipped triangles, the 2019 construction is the answer to
  exactly that, and it is then built with a measured reason.
This moves the stop line: see "To weigh" 2.

## Stage 0: validity is the definition (replaces line C3 and rule M1; closes the torus hole)
Rule V. A vector of whole numbers is valid exactly when the layout it implies is a quad mesh of the piece:
1. every unit segment is used by two cell sides (one on a border), and around every vertex the squares form one
   closed fan (one open fan on a border);
2. its Euler number is the T-mesh's;
3. every critical node is a vertex with no other critical node on it, and has the valence of its quarters;
4. no critical node lies on a marked line or border it is not on.
Nothing else is refused. There is no rule for tori, no rule for pieces without cones and no floor on the length
of a loop: a period of 1 is valid, a period of 0 is not a mesh and falls to 1 and 2.
- How it is computed: lattice points and unit segments on the sides of cells are joined through the T-mesh
  edges (a cell of width zero joins its two long sides); the inside of a cell is a plain grid and is counted by
  formula. Cost per test is the sum of the numbers, not the number of quads.
- Where it runs: in stage II on every step that lowered the energy, in place of the cell-by-cell test. Stage I
  is unchanged (it only adds).
- The old cell-by-cell test and M1 stay in the code as a comparison that changes nothing: counted are the steps
  on which the two disagree, each way.
- M2 (bar the edge and search again), M3 (cells that are no rectangles are not quantized) and M4 (the cap) stay.

Lines of stage 0 (sets: blade 20 solves, `primitives` 204, `closed` 422; plain + 5 replicates as before)
- V1 built-in cases: the six of C8 give the same numbers; a sheared torus whose short period is 0.39 cells
  ends with both periods 1 or more and more than 0 quads.
- V2 no over-ruling and no under-ruling, against the reviewer's `quadcert.py` (kept in
  `tools/bench/review/2026-12-02-part-c/`): on the states the reviewer's `fuzz2.py` makes with its seeds
  (22,053 in its run), its 61 collapsed torus states and its 6 holes, the C++ rule and `quadcert.py` give the
  same answer on every state. A state the rule
  refuses and `quadcert.py` accepts is over-ruling; the reverse is under-ruling. Both must be 0.
- V3 every final vector of the three sets passes `quadcert.py`; C1, C2, C4, C5 hold as in part C.
- V4 a random descent that keeps only steps rule V accepts (as the reviewer's `descent.py`, here run by the
  C++ rule, 3 seeds, 200 kept steps per solve) writes out its last state and every 50th; `quadcert.py` refuses
  none of them, on any solve.
- V5 outputs unchanged with the switch (measurement only, as C6).
Reported, no line: solves whose final numbers differ from part C's, with the step where they part (stated now:
I expect 0, because the old test agreed with the reviewer on every state it was tried on); disagreements between
the old test and rule V; time per solve (stated now: I expect under 3 s for the slowest).

## Stage 1: the numbers go into the solver (2015, section 7)
What the paper does: for a path in the T-mesh between two critical nodes i and j the numbers along it add up to
an offset (X, Y); the constraint is uv(i) = transition(uv(j)) + (X, Y), the transition collected over every
mesh edge the path crosses, its translations being unknowns. One constraint per path of a spanning tree of the
critical nodes, plus one per loop of a system of loops. Then the map is solved again under these constraints.
Construction here:
1. The tracer hands out, for every T-mesh edge, the mesh edges it crosses in order (for an edge that runs along
   mesh edges: one face beside each), and for every critical node its mesh vertex.
2. Paths: a breadth-first tree over the T-mesh from one critical node (the root). Each other critical node is
   tied to the nearest critical node above it in the tree. Loops: the T-mesh edges that are neither in the tree
   nor crossed by a spanning tree of the cells (2 per handle, 1 per border ring); each gives one constraint
   around its loop, unless the solver finds its row already implied by the others (one such loop is expected on
   every piece with a border); that one becomes a check. Every remaining T-mesh edge is not imposed and is
   used as a check (line D1).
3. Solver: each constraint becomes one extra unknown per coordinate, tied to the solver's unknowns by a row
   (as the cone-separation rows are today). New in the solver: an unknown can be given the value it is fixed
   at; these are fixed in the first pass, all at once.
4. Per piece: continuous map as now (blade arm of parts B and C) -> T-mesh -> numbers by rule V -> the system
   is built again with the rows -> first pass fixes them -> whole-map repair with every whole number held ->
   extraction and cleanup as now.
Departures from the paper, stated now (N1-N7):
- N1. No inequality constraints, no IPOPT, no soft start with re-linearisation. The equalities are imposed hard
  at once on our least-squares solve, and flipped triangles are left to our repair step (Garanzha 2021), run
  over the whole map. The paper says of its own way that it is not guaranteed; ours is weaker than the paper's.
- N2. Loops by tree and cotree, not the canonical system of loops of the paper's reference. Any independent
  set of loops gives the same constraint space.
- N3. The energy of the last solve pulls towards the repaired continuous map (what the arm does today when it
  rounds), not towards the field objective as in the paper.
- N4. The root's own two coordinates are not given by the numbers (they say where the grid sits, not its
  shape). They are rounded to the nearest whole number by the existing rule. This is the only rounding left.
- N5. A piece parts B or C cannot handle (contract of part A not met, cells that are no rectangles, any failure
  code) is rounded greedily as today. Such runs are reported apart and are not in the deciding line.
- N6. The kept two-armed nodes at line ends, the order of candidates on ties and the 1e-12 margin (departures
  3 to 5 of the part C results) stay as they are. Changing them now would move part C's numbers.
- N7. The thin-loop floor (loops of 1 or 2) is not in this plan. Such loops are counted; a run that has one is
  listed.
Arms on the blade (24 runs, marked lines, fold fallback off; the settings of parts B and C)
- R1, exists: the arm with greedy rounding. 141 folded faces in 24 runs; 112 in the 20 runs part B traces.
- R2, new control: R1 plus whole-map repair after rounding. Differs from D only in where the numbers come from.
- D: stage 1.
- Best existing arm, for the bar (`cones` + stiffening 10, run `92fa37b63be0+510f205a`): 51 in 24 runs, 42 in
  the same 20.

Lines of stage 1
- D1 rows complete and consistent, every traced solve: after the first pass every whole-number unknown of the
  solver is within 1e-6 of a whole number, and every check edge of step 2 closes within 1e-6.
- D2 the map carries the numbers: the signed area of the map, in cells, equals the implied quads within 1e-6
  of it, every traced solve.
- D3 with the switch off every output is byte-identical.
- D4 no run fails; quads within 0.6 to 1.5 of the target (the output gate's range).
- F, the deciding line, folded faces summed over the 20 traced blade runs:
  PASS if 20 or fewer, and at most half of R2's, and line length followed not more than 2 points under R2's,
  and non-quads not above R2's. FAIL if 42 or more, or not below R2's. Otherwise UNDECIDED.
Reported, no line: bad faces and wrongly wound vertices of the map after the first pass and after the repair;
runs with a clean map; quads extracted against implied quads on runs with a clean map (stated now: I expect
them equal); all 24 runs with the fallback runs apart; time.
How F is read, fixed now:
- PASS: the claim holds on the blade. Next: public sets and models (below), then the plan for the remainder.
- Not PASS with maps that are not clean after the repair on most runs: the solve is the limit, not the
  numbers. Stage 2 is planned and built. The approach is not dropped.
- Not PASS with clean maps on most runs: the folds come from somewhere else than the map (extraction, cleanup,
  geometry). Then "the choice of whole numbers is the limit" is wrong as the only cause, and that is reported
  as the result. Stage 2 would not help and is not built.
Stated now: I do not know which it will be. My guess is 15 to 40 folded faces in the 20 runs, with flipped
triangles after the first pass in most runs and a clean map after the repair in more than half.
After the blade, with no change in between: `primitives` and `closed` (R2 and D; line: no run fails, folded
faces on the runs with a traced solve not above R2's, D1-D4), then the three models once, reported.

## Stage 2, outline only: the construction with the guarantee (2019, section 6)
Built only on the second reading of F above. Its own plan and lines are written then. What it takes: arcs and
nodes moved onto mesh edges and vertices by shortest paths that neither cross nor touch other arcs, mesh edges
split where no such path exists; zero arcs collapsed, zero cells split and collapsed (three operators, the
paper's proposition 6.1); every cell mapped onto its rectangle by a convex-combination map (Tutte); then an
optimiser that keeps every triangle the right way round, for which our repair step is the candidate.

## Rules (anti-ratchet), as in parts B and C
- Lines, sets, arms and readings above are not changed after the first result. A failed line is reported failed.
- At most two fix-and-rerun rounds per failing line, only for a defect in the code, each named in the results.
  A failure of the method is a wall and is reported as one.
- No new switch, tolerance or exemption after results. No run dropped. Every run reported once.
- Stage 0 is finished and reported before stage 1's runs. A fresh worker tries to disprove each verdict.

## Not in this plan
Free borders in the tracer (19 model solves), the thin-loop floor, part A's missing pieces, any change to
master. Everything stays behind experiment switches on `exp/guide-ring-cycles`.

## To weigh (for Kajetan)
1. The order: 2015 step first, 2019 construction only if the map is the limit. Reasons at the top. The cost of
   being wrong: one extra stage before the construction; the gain if right: the deciding number much earlier.
2. The stop line moves. I said: drop the approach if part D does not bring the blade clearly under 72. With two
   stages that holds for stage 1 only on the third reading (clean maps, folds elsewhere). On the second reading
   the decision waits for stage 2.
3. Rule V has no special case, so it cannot decline a legitimate run by a rule of ours; what protects against a
   wrong implementation is V2. What it does not give is a floor: a torus may come out one quad around.
4. N3: pulling to the repaired map or to the field. I keep the arm's behaviour so that R2 and D differ in one
   thing only.
5. N5 means the 4 blade runs part A's substitutes do not clear stay as they are. F is taken on 20 runs.
6. Rule V makes the quantizer's test exact but slower. If the slowest solve goes above about 10 s that is
   reported; a faster test that must agree with rule V would be a later, separate change.

## What would falsify the plan's assumptions
- A check edge that does not close (D1): the numbers of part C would not describe one map, against what the
  reviewer's meshes say.
- The signed area differing from the implied quads (D2): the rows would not carry the quantization.
- Rule V and `quadcert.py` disagreeing on any state (V2).

## Addendum 1, 2026-12-02 17:40 (commit time, workspace clock), before any code: the construction first, the 2015 step dropped
Asked (Kajetan): "Im not sure I agree with the choice. Given that 2019 is more work in code, but guarantee and
stability, and also a newer approach, this seems like the better choice here, try to convince me otherwise.
The validity rule is okay i think. Im not the biggest fan of N1, since weaker parts are the things I wanna
omit. Speed is the least valuable part here, I much rather lean towards a guarantee".
- I tried and could not hold the order. (1) My own guess for the 2015 step was 15 to 40 folded faces against a
  pass line of 20, so its likely outcome was "build the construction anyway". (2) Its weak part, N1, leans on
  the repair step, which our own records show leaving leftovers (4 of 24 blade runs, 46 of 468 `closed` runs on
  the easier continuous map). (3) The one case where it would have saved the big build (clean maps, folds from
  elsewhere) is answered more sharply by the construction: with no flipped triangle by construction, a folded
  quad that is left cannot come from the map. (4) Found while checking: Myles, Pietroni, Zorin 2014 builds its
  guaranteed continuous map with the same machinery (partition, zero cells removed, one map per cell), traced
  on the field. So this build is also most of a guaranteed part A. Read of that paper: abstract, introduction
  and overview only (text lines 13-104); its method sections not read.
- Also read for this addendum: Lyon 2019 appendix A.3 (proof of proposition 6.1) and section 5.2 to 5.2.1.
- Stage 0 (rule V and lines V1-V5) stands as written. "Stage 1" and "Stage 2" above are replaced by the stage 1
  below. N1 to N4 and the control arm R2 fall away with the 2015 step. Lines D1, D2 and F are replaced below.

### Stage 1: the map built cell by cell (Lyon 2019, section 6; aligned borders only)
Steps of the paper, in order, each with its own line:
- E. Embedding. Every T-mesh node becomes a mesh vertex and every arc a path of mesh edges.
- Z. Zero cells. The paper's three operators until none applies: (1) a zero arc is collapsed from a node that is
  not critical onto its other node (a border node moves only along the border), (2) a zero cell with T-joints
  on its long sides is split by new zero arcs across it, (3) a zero cell between two non-zero arcs is collapsed
  by laying one arc onto the other. New paths by shortest path over mesh edges that neither cross nor touch
  other arcs; where none exists, mesh edges are split.
- T. One map per cell. The cell's border goes onto its W x H rectangle, nodes at their whole-number places;
  the inside by a convex-combination map (Tutte).
- S. Assembly. The cells' maps are written into the solver's unknowns (corner coordinates and seam
  translations), every whole number held.
- O. Optimisation that keeps every triangle the right way round.
- X. Extraction and cleanup as now.
Rules of my own, stated now (P1-P9):
- P1. Step E by splitting, not snapping: the mesh edges an arc crosses are split at the crossing points, so the
  arc lies exactly where it was traced. The 2019 paper prefers snapping onto nearby vertices and edges and
  splitting only when needed, but does not give the snapping procedure; splitting is what it names as the
  other way (Myles 2014). Gain: nothing is searched, so nothing can fail to be found, and the partition is
  exactly the traced one. Cost: about two to three times the triangles, and thin triangles.
- P2. Aligned borders only (no virtual arcs). Pieces held back by M3 fall under P7.
- P3. Along a cell's side the mesh vertices between two nodes are placed in proportion to their distance along
  the arc on the surface. The same arc gives the same places in both cells beside it.
- P4. Before step T, a mesh edge inside a cell that joins two vertices of the same side is split. Without it a
  triangle with all three corners on one side has zero area whatever the map does. The paper does not mention it.
- P5. Uniform weights in step T (Tutte, as the paper cites).
- P6. Step O is our own energy (the repair step's: shape and area against the field's frame, Garanzha 2021),
  run from the valid map with the whole numbers held; a step is kept only if every triangle stays strictly
  positive by the exact predicate, otherwise it is halved, up to 20 times, then the optimisation stops. At most
  300 rounds. The paper names other optimisers (Rabinovich 2017, Shtengel 2017), which we do not have.
  Triangles whose area on the surface is under 1e-12 of the mean take no part in the energy; they are still
  checked.
- P7. A piece parts B or C cannot handle is rounded greedily as today, reported apart, not in the deciding line.
- P8. The three small departures of part C (kept two-armed nodes, order on ties, 1e-12 margin) stay.
- P9. No floor on loops of 1 or 2; counted, and a run that has one is listed.
What the guarantee covers, so that the line is read right: after step T no triangle of the map is flipped, by
construction, on the pieces that reach step T. It does not cover the quality of the map (step O has no
guarantee beyond keeping validity), folded quads that come from distortion or from extraction, or the pieces
part A's substitutes do not clear. Proposition 6.1 is proven for the paper's separation test; rule V refuses
the same three cases the proof goes through (two critical nodes together, a critical node on a foreign border,
two parts of a border touching), by my reading of A.3, not by a proof of mine.

Lines of stage 1 (blade first; every traced solve unless said)
- E1 after E: every arc is a path of mesh edges; arcs meet only at nodes; every face lies in exactly one cell;
  every cell is a disc with four corners; the cells' areas on the surface sum to the mesh's within 1e-9 of it.
- Z1 after Z: no operator is left applicable and none was stuck (the proposition says none can be); every zero
  arc is one vertex; every zero cell holds no face; every face lies in exactly one cell of positive size; no
  critical node moved; the border is still covered by border arcs.
- T1 after T: every triangle strictly positive by the exact predicate. This is the guarantee, measured.
- S1 after S: every constraint of the solver holds within 1e-9; every whole-number unknown is whole within
  1e-9; the signed area in cells equals the implied quads within 1e-6 of it; no vertex is wound wrong.
- O1 after O: still no bad face; the energy is not above its start.
- D3 with the switch off every output is byte-identical. D4 no run fails; quads within 0.6 to 1.5 of the target.
- F, the deciding line, folded faces summed over the 20 traced blade runs (R1, the same arm with greedy
  rounding: 112; best existing arm: 42): PASS if 20 or fewer, with line length followed not more than 2 points
  under R1's and non-quads not above R1's. FAIL if 42 or more. Otherwise UNDECIDED.
Reported, no line: mesh edges split in E, P4 and Z; operators applied by kind; quads extracted against implied
quads (stated now: I expect them equal); the worst and median distortion before and after O; time per step.
How F is read, fixed now: T1 and O1 holding means no folded quad comes from a flipped triangle. PASS: the
claim holds on the blade. Not PASS: the folds come from distortion or from extraction and cleanup; which one
is read from the distortion numbers and from where the folded quads lie, and reported as the result.
Stated now: I expect E1, T1 and S1 to hold once the code is right, and Z1 to be where the fix rounds go. For F
I have no better guess than before: 15 to 40 is withdrawn, since it was a guess about another method.
Order: stage 0; then E, Z, T, S on the blade with their lines; then O and X and line F; then `primitives` and
`closed` (no run fails, folded faces on runs with a traced solve not above R1's, all lines above); then the
models once, reported. The anti-ratchet rules above hold for every line here.

## Addendum 2, 2026-12-02 17:45 (commit time), before any code: P1 as two arms, P6 without blind halving
Asked (Kajetan): "P1- are we able to cheaply try some known ways of snapping to check if its really better and
stable? P6 - are we sure that halving is the correct choice here? cant we parametrize it differently and try
to swap some values and coordinates? This is an educated guess from me".
Looked up for this (search results and abstracts only, papers not read): Smith and Schaefer 2015, "Bijective
Parameterization with Free Boundaries" (a line search that computes where the map would stop being valid);
Born, Schmidt, Kobbelt 2021, "Layout Embedding via Combinatorial Optimization" (its abstract: inserting
shortest paths one after another can force later paths the wrong way round and give very bad embeddings).
- P1, replaced: step E has two arms behind one interface; steps Z to X are the same code for both.
  - E-split, the reference: as P1 above.
  - E-snap: an arc is laid on mesh edges along the border of the strip of triangles it was traced through, a
    node on a vertex of its triangle. Staying inside the traced strip fixes the way round every cone and
    handle, which is what plain shortest-path insertion gets wrong (the 2021 abstract). Where two arcs or two
    nodes would need the same edge or vertex, that place is split as in E-split. This is my procedure; the
    2019 paper gives none. It is the split arm plus a rule for when a split is not needed, so the split arm is
    built first in any case.
  - Both arms go through every line (E1 to F) and both are reported. Reported per arm with no line: triangles
    added, triangles with a smallest angle under 1 degree, splits, the farthest an arc was moved.
  - Which arm later work uses, fixed now: an arm must hold E1, Z1 and T1 on every solve; of those the one with
    fewer folded faces in F; within 5 folded faces of each other, the one with fewer triangles.
- P1b, new, split arm and split places of the snap arm: the pieces of one original triangle between the arcs
  are flat, so they can be triangulated any way without changing the surface. They are triangulated by the
  Delaunay rule (largest smallest angle). This is the "swap" that costs nothing.
- P6, replaced: the step length is not found by trying. Along a step the signed area of every triangle is a
  quadratic in the step length; its smallest positive root over all triangles is the first length at which
  the map would stop being valid. The step taken is the smaller of 1 and 0.9 of that. It is halved only while
  the energy does not go down (at most 20 times). The exact predicate is still run after every kept step; a
  bad face there is a failure of line O1, not something handled. Why this and not halving: our energy stays
  finite at a flipped triangle (that is what lets it repair), so "the energy went down" does not mean "still
  valid". The cap of 300 rounds and the 1e-12 area rule stay.
- Reported for step O, no line: rounds, and in how many the step was limited by validity to under 0.01. That
  is the stall this step can still run into from a Tutte start, and neither rule removes it.
- Not built now, listed so they are not lost: edge flips during step O (a triangle that limits the step for
  many rounds is flipped away, allowed where both triangles lie in one original triangle); convex constraints
  around the valid start solved as a quadratic program (Myles 2014's last step; needs a solver we do not
  ship); coordinates in which every value is a valid map (Penner coordinates, 2024 and 2025 papers: known to
  me from a summary and an unread text), which is another road to part A, not a replacement for step O.

## Addendum 3, 2026-12-02 17:56 (commit time), before any code: how the two tests are run, and part A's candidates
Asked (Kajetan): "Remember the candidate for part A, since this is a real thing we have to try. Run the tests
for both things and lets see what happens, I want concrete results, measured, not guessed or overestimated".
- Part A's candidates, recorded so they are not lost; neither is in this plan: (1) coordinates in which every
  value is a valid map (Penner coordinates; Capouellez and Zorin 2024, feature-aligned version 2025; known to
  me from a summary and an unread text); (2) Myles, Pietroni, Zorin 2014: the partition traced on the field
  and mapped cell by cell, which shares its machinery with this part D (abstract and overview read only).
- The tests of P1 and P6 are run first with a reference written in Python on a dump of the tracer (mesh, exact
  map, paths, nodes, arcs, cells), in exact rational arithmetic where the construction is combinatorial. It is
  not the product code; it stays as the second route against which the C++ steps are checked later. Lines E1
  and T1 apply to it as written, except that in step T the solve is in floating point and "strictly positive"
  is read from the sign of the floating-point area, with the smallest area reported. Line F needs the
  extraction and so the C++ steps; it is not run in this round.
- Step E uses no numbers of part C, so it runs before stage 0. Stage 0 still comes before step Z.
- E-snap, how it is computed: start from the split mesh and take inserted vertices away again by collapsing
  each along the mesh edge (or into a corner of the face) it was inserted on, as long as the collapse is legal:
  the surface stays a manifold (link condition), no triangle of the face turns over or goes flat, no two arcs
  and no two nodes come to share an edge or a vertex they did not share. Smallest move first. What cannot be
  collapsed stays split. This is the arc moved onto the border of its traced strip, with the topology kept by
  construction; the surface ends up as the original mesh wherever all inserted vertices are gone.
- Reported for P1, per arm and set: solves; E1 held or not, by clause; triangles before and after; inserted
  vertices left; triangles with a smallest angle under 1 degree and under 0.1 degree; the smallest triangle
  area against the mean; for the snap arm the largest move against the mean edge length, and collapses refused
  by cause.
- P6 is measured as two arms from the same start with the same energy: O-halve (addendum 1) and O-root
  (addendum 2). Reported per arm: rounds, rounds limited by validity to a step under 0.01, the energy at the
  end, bad faces at the end (0 is required of both).
- Test bed for step T and for P6 before step Z exists: the numbers after stage I. Every edge is 1 or more
  there, so no cell has zero size and step Z has nothing to do, and the layout is a valid one on the real mesh
  with about twice the wanted quads. T1 measured on it is a test of step T, not the T1 of the final layout,
  and nothing about folded faces follows from it.

## Addendum 4, 2026-12-02 18:18 (commit time; written before the P6 code, committed with it): its arms and its limits
- The Python reference has no Newton step of its own, and a step rule measured with another optimiser would
  not carry over. So P6 is tested with the C++ repair class itself (its energy, its projected Newton step), fed
  the per-cell start from the Python reference: the unknowns are the vertices inside the cells; the vertices on
  arcs are held where step T put them. This tests the step rule on real starts. It is not the whole step O
  (there the arcs move too), and its end energy is not the quality of a final map.
- eps is fixed at 1e-10 from the start (the start is valid; the class otherwise starts at 1 and may pass through
  flipped states). No alignment term (the cells' frames are turned against the reference charts). Target of a
  triangle: its shape in the continuous map; weight: that shape's area. 75 updates of 4 Newton steps (300
  rounds); the class's own stop rule (the energy falling by less than 1e-3 over an update) is left as it is.
- Three arms, one more than addendum 3 named, added before any run:
  - H0, addendum 1 to the letter: halve until no triangle is flipped; the energy is not asked.
  - H1: halve until no triangle is flipped and Armijo's condition holds (the class's present search plus the
    validity test). This is what "halving" means when done properly.
  - R, addendum 2: 0.9 of the first step length at which a triangle would turn over (or 1), then halve while
    the energy does not go down.
- Reported per arm and embedding: rounds taken, kept steps under 0.01, steps cut by validity, the energy at the
  start and the end, flipped triangles at the end (0 required), the smallest determinant at the end, time.

## Addendum 5, 2026-12-02, before these runs: a mixed embedding, and a check of one explanation of mine
Asked (Kajetan): "About distortion when snap is worse, are we able to do something with the cell borders
themselves? Are we able to dynamically swap between two methods for the best results?"
- Known when this was written: on the blade, with the cells' borders held, the snap arm's energy is about half
  again the split arm's (474,734 against 311,402 at the start), while it has a fifth of the thin triangles.
- Mixed arms, thresholds fixed now: the snap procedure, but an inserted vertex may only be collapsed onto a
  vertex within 0.10 (arm mix-10) or 0.25 (arm mix-25) of the length of the mesh edge it was inserted on (for a
  vertex inserted inside a face: of that face's mean edge length). Reported for each next to split and snap, on
  the blade: E1, T1, triangles, triangles under 1 degree, and the energy at the start and the end of the P6
  test with rule R. No line; this is a look at whether a dial between the two arms is worth carrying.
- Not changed in this round: rule P3 (where vertices sit along a border) and the held borders of the P6 test.
- A check of my own explanation. I told Kajetan the P6 runs end after 8 to 20 rounds "because the cell borders
  are held". That was inferred. The other candidate is the class's stop rule (an update that lowers the energy
  by less than 1e-3 ends the run). Diagnostic, blade only: the same runs with that share set to 1e-9. If the
  energy then falls much further, my explanation was wrong and the stop rule was the limit.

## Addendum 6, 2026-12-02, before any code for step Z: its order and its size
Asked (Kajetan), on doing step Z next in the Python reference on part C's final numbers: "Yeah, no objections
here, if something happens on step Z, we can work from there".
- Order changed against addendum 3: step Z is built and tested (Python reference) before stage 0. Reason: the
  646 final layouts of part C were certified as meshes by the reviewer's `quadcert.py` this morning, so step Z
  has valid numbers to work on today, and it is the step with the most risk. Stage 0 changes how the quantizer
  tests validity and is expected to change none of these numbers; it still comes before line F.
- What step Z meets on those numbers, counted from the quantizer's dumps (my count, one route):
  | Set | Solves with a zero cell | Cells | Zero strips (one size 0) | Cells with both sizes 0 | Strips with one edge on each long side | Strips with something critical on both long sides | Zero edges inside a side of positive length on both its cells |
  |---|---|---|---|---|---|---|---|
  | Blade | 20 of 20 | 5,226 | 1,011 | 0 | 468 | 396 | 408 |
  | `primitives` | 186 of 204 | 14,450 | 2,572 | 6 | 975 | 677 | 996 |
  | `closed` | 405 of 422 | 14,152 | 3,320 | 26 | 1,374 | 1,140 | 1,253 |
  So no easy subset carries the sets: a fifth of the cells are zero strips, a third of those cannot simply be laid
  onto one of their long sides (something that must not move sits on both), and zero edges between two cells of
  positive size (where a path has to be moved, the paper's operator 1 in full) occur in the hundreds per set.
- Line Z1 stands as written in addendum 1. After step Z, step T is run again on the final numbers; line T1 then
  is the T1 of the plan (not the test on stage-I numbers).
- Not decided here, to be written before the code: how the three operators are carried out on the embedded mesh
  (which triangles change cell, where a cut may end, when an edge is split).

## Addendum 7, 2026-12-02, before any code for step Z: how the operators are carried out
The paper moves arcs one at a time (collapse a zero arc, split a zero cell, collapse a simple zero cell) and
finds each new path by a shortest-path search. The reference does the same thing from the other end: it moves
triangles between cells, and the arcs are then wherever two cells meet. My formulation; what must come out is
fixed by the numbers and is checked against them (Z2 below), so a wrong formulation cannot pass unseen.
What must come out. The numbers define a layout without zero cells (the one the certificate builds): the cells
of positive size, and along each of their sides the nodes at whole-number places. Step Z has to hand every
triangle to one cell of positive size so that the cells' borders on the mesh are that layout.
Rules (Q1-Q7):
- Q1. Zero strip (one size zero), with long sides L and R that the layout lays on one curve. At every height
  along it one of the two sides is kept and the strip's triangles there go to the cell across the other side.
  A side is kept wherever it carries something critical (a critical node, a marked line, a border); rule V
  says both never carry one at the same height. Elsewhere the side kept is that of the nearest critical thing
  along the strip, L if there is none.
- Q2. Cuts across a strip, each a path of mesh edges from L to R inside the strip: (a) where the kept side
  changes, between the two critical things, from a vertex inside the L edge there to one inside the R edge;
  (b) at every node of the side that is not kept, ending on the kept side at the node with the same
  whole-number height if there is one, else at a vertex inside the edge that spans that height. The pieces
  between cuts go to the neighbours named by Q1.
- Q3. A neighbour that is itself a zero cell takes the triangles and is dealt with in its turn. Order: strips by
  index; the loop ends when no zero cell is left (each turn removes one).
- Q4. Cell with both sizes zero: all its triangles go to the neighbour across the first side that is not
  critical; its nodes become one.
- Q5. Zero edge with cells of positive size on both sides (two T-joints the layout puts on one point): the stem
  of the node that is not critical (the lower index if neither is) is moved to the other node: a path of mesh
  edges inside the cell between the stem and the zero edge, from the other node to the stem's first vertex
  after its own node, and the triangles between that path and the zero edge change to the cell behind the
  stem. Done after all zero cells are gone.
- Q6. A path that does not exist. Paths are shortest paths over mesh edges inside one cell that touch its
  border only at their two ends. If there is none, every edge of that cell that joins its two long sides (for
  Q5: every edge that has one end on the zero edge) is split at its midpoint and the search is repeated, at
  most 4 times; then the solve is counted as stuck. Splits are inside flat triangles and do not change the
  surface.
- Q7. Afterwards the border of every cell is read from the mesh: its vertices where three or more cells meet,
  where a critical node sits, and at the mesh's border are its nodes, and the paths between them its edges.
Lines of step Z (they replace Z1 of addendum 1, which was worded for the paper's operators):
- Z1 no solve stuck (Q6); every triangle in exactly one cell of positive size; every cell a disc; surface area
  unchanged; no critical node's vertex and no edge of a marked line or border changed.
- Z2 the borders read by Q7 are the layout the numbers define, computed apart from step Z by the certificate's
  construction (unit squares glued through the T-mesh edges): the same cells, around each cell the same nodes
  in the same order at the same whole-number places, the same neighbour across every unit of every side.
- Then T1 on the final numbers, both embedding arms and mix-10, as the plan's T1; and the reviewer's grid-map
  test (`gridcheck.py`) on the result as the second route.
Reported, no line: strips by kind, cuts, switches, edges split by Q6, Q5 moves, triangles that changed cell.
Stated now: I expect the first run to fail somewhere in Q2 or Q5 on cells one triangle wide, and Q6 to be
where the fix rounds go. Anti-ratchet rules as before.

## Addendum 8, 2026-12-03, before any code for step Z: what Z2 proves and what it does not
Asked (Kajetan): "I am not sure that Z2 is a strict thing that makes your wrong formulation pass unnoticed, can
you prove it?" I had written that because of Z2 a wrong formulation of mine cannot pass unnoticed. As written
that is not provable, and part of it is false. No paper was consulted for this addendum; the argument is mine.
- What can be proven. Let Z1 hold (every triangle in one cell, every cell a disc when cut open along its
  border, the mesh a manifold) and let Z2 hold in the strict form below. Then the cells on the mesh are the
  layout: there is a one-to-one map from the layout's rectangles onto the cells that respects every gluing.
  Sketch: (1) a manifold triangulation glues the cut-open discs only by pairing border pieces two by two (a
  mesh edge has at most two triangles), and which border points fall on one vertex follows from those pairings
  (the corners around a vertex form one fan); (2) the layout is the rectangles glued by pairing unit pieces,
  and for a layout rule V accepts the same holds; (3) Z2 strict says the two pairings are the same pairing, so
  a map chosen on each paired piece once and used on both of its sides extends over the discs and passes to
  the glued surfaces. Hence an error of step Z in the combinatorics (a strip given to the wrong side, a stem on
  the wrong side of a node, two T-joints left apart, a cell that is no disc, a node missing or out of order)
  breaks Z1 or Z2.
- Z2, strict form (replaces the wording of addendum 7, which was too weak: "the same neighbour across every
  unit" cannot tell two stretches apart along which the same two cells meet twice, and that is common around
  cones and on tori). Read around each cell the pieces of its border between nodes (Q7). There must be one
  assignment of whole-number places to those nodes, cell by cell, under which (a) every cell's border is its
  rectangle's, corner for corner, (b) every piece lies, on each of its two sides, on the stretch of the side
  that the layout glues to the stretch on its other side, unit for unit and in the opposite direction, and
  (c) every critical node of the T-mesh is at its own vertex and at its own place. Nothing else passes.
- What Z2 cannot see, in any form: which of several ways the layout lies on the surface. Turn a correct result
  once around a handle, or once around a ring of cells that encloses cones: every cell is still a disc, every
  gluing is the same, no cone has moved. Z1 and Z2 hold; the map is valid and winds once more than it should.
  Step Z cannot do this if it is written as planned, because each of its moves happens inside one disc (one
  strip, or one cell); but that is a statement about the code under test, not a check of it.
- Z3, new, measured after step T: for every pair of critical nodes joined by a path of the tree, and for every
  loop, of the T-mesh as it was traced (before step Z), the final map is carried along that traced path on the
  surface, and the offset it gives must be the offset the numbers give along the same path. These are the
  2015 paper's constraints, used as a test. A turn of the kind above changes these offsets in general. I
  cannot prove that it changes them always, so Z3 is strong evidence against a wrongly wound result, not proof.
- Who builds the layout for Z2: not step Z's author's own new code, but the first reviewer's `quadcert.py`
  construction (unit squares glued through the T-mesh edges), which was written apart from mine and agreed
  with the quantizer on 646 solves. If it and step Z shared a wrong idea of how zero cells glue, Z2 would be
  blind to it; the test that does not depend on the layout at all is the next point.
- Validity does not rest on Z2. Whether the final map is a valid integer-grid map (no triangle of area <= 0,
  a quarter turn and a whole-number shift across every arc, the right angle at every cone and vertex) is tested
  on the map itself by T1 and by the first reviewer's `gridcheck.py`, whatever step Z did. Z2 adds that it is
  this layout, Z3 that it lies the right way round.

## Addendum 9, 2026-12-03, before any code for step Z: what Q1-Q7 leave open, decided now
Written while designing the code, before a line of it ran. Facts used, from the dumps of two blade and two
`closed` solves (my probe, one route): a cell can lie on both sides of one of its own arcs; a solve of the blade
has about 30 held edges of length 0 among about 115 edges of length 0; the tracer's cells and the quantizer's
cells have the same sides (4 of 4 solves).
- State. Three things on the mesh and nothing else: the walls (mesh edges that are cell borders; each knows the
  T-mesh edge it came from, or that it is a cut, and whether it is held: marked line or mesh border), the cell
  of every triangle, and pins (mesh vertex -> point of the layout) for the T-mesh's nodes and for every vertex
  where a cut ends at a whole-number height. Cells are told apart by walls, not by their triangles' names (a
  cell that meets itself). A wall is of length zero if it is a cut or its T-mesh edge has x = 0; a stretch of
  walls between two nodes is of length zero if all its walls are. Sides, nodes and heights of a cell are read
  from the mesh whenever they are needed and are not carried in tables (Q3 changes them under way).
- Layout points for step Z's own use: its own union-find (the whole-number points of every edge; in a cell
  with one size zero the two long sides glued point to point). Z2 does not use it (addendum 8).
- Q1/Q2 made exact. A strip's two ends are the two runs of zero walls that hold its points of height 0 and H;
  no cut is made at heights 0 and H. Heights are taken on the grid 0, (0,1), 1, ... A side is critical at a
  whole height if a critical node is pinned there or a held wall ends there, and on a unit if a held wall lies
  in it. Both sides critical at one grid place: the solve is stuck ("critical on both sides"). A switch goes
  into the unit next to the grid place where the kept side changes. A cut from a node of the side not kept
  ends at a pinned vertex of that height on the kept side; if there is none, at a free vertex of the kept side
  between the neighbouring pins and above all earlier cuts, which is then pinned; if there is no such vertex
  the kept side's mesh edge there is split at its midpoint (a held edge stays held in both halves). The same
  for the two ends of a switch, which are not pinned. Cuts are made from the bottom up and the piece below
  each cut is handed over at once, so every search runs in what is left of the strip.
- Q4: the cell's triangles go to the cell across the first wall of its border that is not held and has another
  cell behind it; its other walls stay as walls of length zero.
- Q5, general form (Q5 as written covered one stem). After all zero cells are gone every stretch of length
  zero between two nodes is contracted: one end node a moves to the other, b. The walls at a other than the
  stretch, in their order around a, are s_1..s_k. One of them (s_j) takes over the stretch's path; s_1..s_(j-1)
  are moved to b one after another on one side, each by a path inside the cell next to the stretch on that
  side, and the triangles between that path and the stretch go to the cell behind the moved wall;
  s_k..s_(j+1) the same on the other side. A held wall is never moved: if a has one held wall besides the
  stretch it is s_j, if it has two or a is a critical node, a cannot move. If both can move, the node with
  fewer walls moves, then the lower vertex number; if neither can, the solve is stuck. With no held wall,
  j = (k+1)/2 rounded down. This replaces "the lower index" of Q5.
- Q6 replaced, because a guarantee is to be had. If a search finds no path, every inner edge of that region is
  split at its midpoint (each triangle into 2, 3 or 4, with the midpoints of one triangle joined; a region of
  one triangle gets its centre). After one such round a path that touches the region's border only at its two
  ends exists between any two vertices of the border of a disc: the midpoints are inner vertices, the
  midpoints of one triangle are joined, the triangles of a disc are joined through inner edges, and every
  border vertex has an inner edge to a midpoint (if it had none, its triangle's far edge is inner and its
  midpoint is joined to it). So a second failure means the region is no disc, and the solve is stuck. Cost,
  stated: every refined region has up to 4 times its triangles; counted and reported.
- Stuck, all kinds, each counted (none is repaired): critical on both sides; a strip with itself across its long
  side; a strip whose heights cannot be read (a pin not on its line, a node without a pin, the same layout
  point at two heights); no path after refinement; a zero stretch between two nodes that cannot move; a zero
  stretch from a node to itself.
- Z1's "nothing critical moved", made exact: every critical node's vertex is where it was and is a node; every
  held mesh edge, or both halves of one that was split, is a wall.
- Step T after step Z places only nodes (vertices where three or more walls meet, critical nodes) at whole
  places; a pin that is no longer a node is not placed. The places it uses are the assignment Z2 tests.
Stated now: besides the places named in addendum 7, I expect trouble where a strip's height cannot be read
after it took triangles (Q3), and with held lines at zero stretches.

### Addendum 9, one change, 2026-12-03, written with the code and before its first run
Addendum 9 called a solve stuck when a held wall ends on one side of a strip at the height where a held wall
begins on the other. That is a layout the numbers may well hold (two held lines that meet across a strip), so it
is handled, not refused. Exact rule as coded: the kept side is decided per unit (a held unit keeps its side; both
sides held in one unit, or two critical nodes at one height, is stuck; elsewhere the side of the nearest held
unit or critical node, the first side on a tie or if there is none). Where it changes between two units, the cut
goes inside the lower unit if that unit is not held, else inside the upper unit if that is not held, else from
the top-most vertex of that height on the one side to the lowest on the other (both must be pinned, else stuck);
that last cut is a stretch of length zero between two nodes and is left to Q5. A critical node on the side not
kept is the start of a cut like any node and is likewise left to Q5. A strip with one layout point at two of its
heights is counted as stuck, not read by order.

## Decisions before addendum 10 (Kajetan, 2026-12-03 11:40), no code yet
- Q6's cost (triangles added by refining a whole region) is parked for last: "now the sole focus is guarantee".
- A held piece that cannot be kept as a wall: "It should count and go on" (the solve is not stuck; the loss is
  counted). Consequence to be written into addendum 10: Z1's held clause as worded in addendum 9 then cannot hold
  on such a solve; it stays reported as failed there, and any reworded line is a new line with a new name.
- Addendum 10 is to hold, each as an exact rule before code: held pieces of length zero at a strip's end count as
  critical; heights read in order along the side; walls at a critical node at a strip's end protected; P4 replaced
  by a split that joins the midpoints of one triangle. Without a rule change: T1's verdict gets its three missing
  counters; border places computed so that both cells of a wall get the same floats and nodes land on whole numbers.
- Not known, said to Kajetan: whether these close Z1. Measured only: the held rule on the blade's split arm by
  the reviewer's trial (17 losses to 1; side effects not tested by Z3 or on other arms). Never run: the tori
  reading, the rule for a critical node at a strip's end (its cause is inferred), the new P4.

## Reading list for after the reset (2026-12-03 12:45; found by three web searches, NOTHING below was read
beyond the search results' snippets unless marked "have text")
Kajetan, 12:40: the triangle bookkeeping stays "until a bigger obstacle comes up"; addendum 10 takes the paper's
wording wherever it has one and marks every other rule as mine.
1. Lyon, Campen, Bommes, Kobbelt 2019, sections 5.2.1 and 6 in full (have text, /tmp/papers/lyon2019.txt; read
   so far: definitions 6.1, 6.2, the three operators, the implementation paragraph, appendix A.3). Needed for:
   addendum 10's rules as the paper words them, and stage 0.
2. Myles, Pietroni, Zorin 2014, the zero-chain collapse the 2019 paper generalises (have text, 14fieldtrace.txt,
   read to line 104 only). Needed for: how they order collapses and refine.
3. Floater 2003, "One-to-one piecewise linear mappings over triangulations", Math. Comp. 72, 685-696
   (ams.org/journals/mcom/2003-72-242/S0025-5718-02-01466-7). Needed for: the exact statement about dividing
   edges when border vertices are collinear (our rectangle sides); I quoted it from memory to Kajetan.
4. Shen, Jiang, Zorin, Panozzo 2019, "Progressive Embedding" (par.nsf.gov/servlets/purl/10132345), and the
   exact-arithmetic embedding paper found beside it (cybertron.cg.tu-berlin.de/projects/EEEA/media/paper.pdf).
   Needed for: step T has no floor in floats (review, claim B); decide between an exact check, an exact solve
   and another construction.
5. Zaslavsky's circuits of signed graphs (as quoted in arXiv 1210.0943, theorem 1.1.1) and arXiv 1810.02082
   (Graver basis of signed-graph incidence matrices). Needed for: questions 1 and 2 of the Grześkowiak doc and
   the pair-move test of stage II.

## Read on 2026-12-03 from PDFs Kajetan attached (full text; figures seen only for the third)
- Floater 2003 (13 pages, text). Theorem 6.1: a convex combination map that sends the border homeomorphically onto
  the border of a convex region is one-to-one if and only if no dividing edge (an inner edge with both ends on the
  border) is mapped into that border. For a rectangle: no inner edge with both ends on one side, which is what P4
  removes. So step T is fold-free in exact arithmetic with P4 as it is; lemma 4.3 puts inner vertices strictly
  inside but gives no distance. What I told Kajetan from memory was right. Needed and kept: distinct border places
  in order, positive weights.
- Zaslavsky, "Signed Graphs and Geometry" (32 pages, text). Section 2.6: bidirected graph = oriented signed graph.
  Section 2.4 with corollary 3.2: the minimal dependent column sets of the incidence matrix are the frame
  circuits (a positive circle; two negative circles sharing one vertex; two disjoint negative circles and a
  joining path; a half edge counts as a negative circle, which is our border edge). Nothing on Graver or Hilbert
  bases and no coefficients: "entries of 2 on the joining path" stays my guess.
- Shen, Jiang, Zorin, Panozzo 2019, "Progressive Embedding" (13 pages, pages viewed). Tutte in double precision:
  80 of 2,718 genus-0 models with flipped triangles by exact predicates (2.9 %). Multi-precision solves them but
  cannot be rounded back (rounding flips; snap rounding collapsed 6.3 % of one model's vertices). Their method:
  mark a triangle invalid if its area is negative OR its symmetric Dirichlet energy is above 1e20, collapse inner
  edges until none is invalid, re-insert the vertices one at a time keeping every triangle valid, smoothing in
  between. Proven in exact arithmetic (theorem A.8, lemma A.11, theorem A.12), no guarantee in floats (their
  figure 13 is a failure). Needs no inner edge between two border vertices (they split such edges: our P4).
  Their MatchMaker++ traces paths by Dijkstra and adds Steiner points when there is no path (our Q6's idea).
  Reference code: github.com/hankstag/progressive_embedding, licence NOT checked (repo rule: check before use).
- Consequence for addendum 10 (to be written, not decided): T1 gets a floor (a triangle is also invalid above a
  quality threshold, not only at area <= 0), and a cell that fails it is repaired by collapse and re-insertion
  inside that cell, re-implemented from the paper. A stronger P4 alone adds no proof.
- Still not obtained or read: arXiv 1810.02082 (Graver basis of signed-graph matrices), the exact-arithmetic
  embedding paper (TU Berlin), Lyon 2019 section 5.2.1 and Myles 2014 (both have text in /tmp/papers).
- Huh, Kim, Park, "On toric ideals arising from signed graphs" (arXiv 1810.02082v2, 29 pages, text; figures not
  seen). Theorem 3.1: the primitive binomials (the paper says these are known to form the Graver basis) of a
  signed graph's incidence matrix are the even-signed closed walks whose multigraph is built from cycles of
  length >= 2 glued at single vertices, every vertex in at most two cycles, and whose every split into two closed
  walks gives two odd-signed walks. A vertex term is "unbalanced" when the two edges there have the same sign at
  it; the binomial's two sides alternate at unbalanced terms. My reading for our matrix, NOT stated in the paper:
  entries of Graver elements are in {0, +-1, +-2}; the non-negative ones (the Hilbert basis of the cone) are the
  walks with no unbalanced term, i.e. strips that cross every cell from a side to the opposite side; the
  mixed-sign ones are loops of strip pieces with alternating signs that turn back inside a cell, which is more
  than "one strip minus another". Not covered by the paper: columns with one entry (our border edges) and
  multiple edges (it assumes a simple graph). Proposition 3.3 gives the rank (|V| - 1 without an odd-signed closed
  walk, |V| with one).
- Finnendahl, Bogiokas, Robles Cervantes, Alexa 2023, "Efficient Embeddings in Exact Arithmetic" (17 pages, text).
  Exact, guaranteed embeddings from Schnyder realizers in integers. Not usable for step T as it is: it needs a
  border of three vertices and cannot hold border vertices at given places (their section 8). Useful facts: on one
  mesh, doubles report 17 flipped triangles as fine and 14 fine ones as flipped, so the sign must be taken exactly
  (we do); the Tutte system in rationals is feasible only for very small meshes (our cells are small: to be
  measured); Progressive Embedding failed for them from some tens of thousands of vertices.
- Own checks that follow from the signed-graph papers, for after the reset (none run; Kajetan, 12:51: do not ask
  a mathematician to confirm a published theorem): (1) compute the Graver and Hilbert bases of a few small
  T-mesh matrices and compare with my reading of theorem 3.1 (entries in {0, +-1, +-2}; non-negative elements =
  strips; mixed elements turn back inside a cell); (2) per solve, is the signed graph balanced (no odd-signed
  closed walk; by proposition 3.3 the rank is then |V| - 1)? If balanced, the matrix is a digraph's and +-strips
  are the whole Graver basis; my guess is that imbalance comes from cones; (3) the pair-move test of stage II,
  now better put as: search for an improving even-signed closed walk with turn-backs (in the signed double cover).

## Talk with prof. Grześkowiak (Kajetan, 2026-12-03 16:33)
He could not answer any of the questions and directed Kajetan to dr Bartosz Naskręcki and Wojciech Kowalewski.
The four questions of the doc "Quadami: rozmowa z prof. Grześkowiakiem" therefore stand open as written (the
theorem's reach to border edges and multiple edges; the validity condition as extra rows; when +-strips suffice;
the winding question), as do the three own checks listed above.

## Order for Saturday 2026-12-05 (Kajetan, 2026-12-03 16:35): the checks go first
1. The three own checks from the signed-graph papers, before anything else: (a) per solve, is the signed graph
   balanced (no odd-signed closed walk); (b) Graver and Hilbert bases of a few small T-mesh matrices against my
   reading of theorem 3.1; (c) can a mixed move (a closed walk that turns back inside a cell) improve stage II.
2. Then the reading (Lyon 2019 sections 5.2.1 and 6 in full, Myles 2014), then addendum 10 before any code.

The two people prof. Grześkowiak named, fields as Kajetan gave them (from another thread's search; NOT checked
by me, no source opened):
- dr Bartosz Naskręcki: number theory and arithmetic geometry (elliptic curves, K3 surfaces, Diophantine
  problems), and topological methods in crystallography. My match: the winding question first (whole-number
  offsets, the grid's symmetry group, a surface with cone points), then the toric-ideal questions (the theorem's
  reach, the validity condition as extra rows).
- dr Wojciech Kowalewski: computer graphics, geometric modelling, simulation. My match: none of the doc's four
  questions; for him a different, short note on the pipeline's practical side (the per-cell map without a floor
  in floats, held lines, who works on parametrization). Whether he knows integer-grid maps is not known.

## Stage II is left alone for now (Kajetan, 2026-12-06 10:39)
The finding of 2026-12-06 (valid improving steps at part C's final numbers on every blade solve; results note of
that day) is parked: part D first, stage II before line F. Kajetan's concern, to be met before anything is built
on it: the validity test used in that check is the reviewer's Python transcription of the C++ and may differ from
the binary. To do then: a hook in the C++ that runs the binary's own `valid()` on given numbers, the search's
steps re-tested with it, and a fresh disprover.

## Addendum 10, 2026-12-06, before any code: step Z where it fails, and step T's floor and exact borders
Asked (Kajetan, 2026-12-06 14:36): write it; nothing else needs re-running. It holds the decisions of 2026-12-03
("Decisions before addendum 10") as exact rules. No code of it exists and none of its rules has been run. Labels:
[R] read in the paper, [M] measured, [I] inferred, "ours" = not in any paper read.

### Prior art (register rules 2 and 4)
Notes opened for this addendum: `2026-12-02-lyon-2019-read.md`, addenda 6 to 9 above, `2026-12-03-results-part-d-step-z.md`,
the step Z review's `REPORT.md`, `2026-12-06-reading-three-debts.md`, `2026-12-06-recheck-ledger.md`, and the notes
of 2026-12-03 above on Floater 2003 and Shen 2019. Texts read again today for it: Lyon 2019 section 6.1 and
appendix A.3 (in full); Myles 2014, the passage on zero chains and their collapse (lines 908 to 1012 of the text;
first notes on it, the register's debt for this addendum); Campen 2015 sections 9 and 10. Shen 2019 was not
re-read. No web search was run; the register's rows were the search.
Who already answers what:
- Where a cut across a zero cell ends. [R] Lyon 2019, operator 2: a T-joint is extended to the node on the
  opposite side "which has the same quantized distance to either end of the zero-patch", else to a new node made
  by splitting the arc there (critical if the arc is). [R] Myles 2014 extends the T-joints of a zero chain's quads
  to the opposite sides in the same way. Rule R1 takes this wording. Addendum 9 read heights from layout points
  instead: ours, and the cause of 143 stuck solves.
- Which side of a zero cell stays. [R] Lyon 2019, operator 3: one non-zero arc takes the other's place; if one is
  on the border the other one moves; nothing more is said. [R] Myles 2014: the choice of the removed vertex "is
  not important" for partitions that meet its proposition 4. Neither says what a marked line does here. Rule R2
  is ours beyond "the border stays".
- Critical nodes do not move. [R] Lyon 2019, definition 6.2 and operator 1. Kept.
- No path between two vertices. [R] Lyon 2019 (refinement by splitting a few edges), Heistermann 2023 appendix A (face splits),
  Shen 2019 (Steiner points). Q6 is not ours; unchanged here.
- Order. [R] Lyon 2019 applies its three operators in any order until none applies, a zero cell after its zero
  arcs. Ours: all zero cells first, then all zero stretches (addendum 7; kept, Kajetan 2026-12-03). [R] Lyon's
  proof that the process ends (A.3) is for its operators and does not cover ours.
- A map triangle that is too thin. [R] Shen 2019: invalid if the area is negative or the symmetric Dirichlet
  energy is above 1e20; repair by collapse and re-insertion; proven in exact arithmetic only.
- Zero loops. [R] Myles 2014 warns that collapsing a chain that contains a zero loop can change the topology and
  calls a chain admissible only without one. Not met by any rule here; see "Not in this addendum".

### Two causes measured today, before the rules [M] (probes on public fixtures; no rule was run)
- "A critical node on no wall" (1 `closed` solve; fixture `ellipsoid_0.15_0.003/quality-t500/u2`): the node
  (T-mesh node 49, two T-mesh edges, both of number 0, neither held) lost both its walls in Q4, each to another
  cell with both sizes zero. My cause of 2026-12-03 (a strip's end) was inferred and is wrong.
- "A strip side that touches itself" (3 `closed` solves; fixture `ellipsoid_0.15_0.03/quality-t150/u0`): a spur
  of walls of length zero (T-mesh edges 93 and 94, both 0) hangs from a critical vertex into the strip; the walk
  round the strip's border runs out along it and back, so the side passes four vertices twice.

### Rules
- R1. Heights by distance along the side (replaces "heights are read from layout points"; [R] wording).
  Every pin carries, besides its layout point, its place on a T-mesh edge: (edge, offset), offset a whole number
  from 0 to that edge's number; a T-mesh node has offset 0 or the edge's number on every edge that ends at it. A
  side is read from the strip's lower end: the height starts at 0; along a run of walls of one T-mesh edge from
  one pinned vertex to the next it grows by the difference of their offsets; cut walls add 0; a vertex without a
  pin has no height. If the side's total is not the strip's height the solve is stuck ("a side whose length is
  not the strip's"). The strip's list of layout points by height is used only to give a new pin its layout
  point; one layout point may stand at several heights, and "one layout point at two heights" is no longer a
  reason to be stuck. A new pin at whole height q on a wall of edge e gets the offset of the nearest pin below
  it on e plus the difference of the heights (minus, if e runs against the side).
- R2. The kept side (replaces the rule of "Addendum 9, one change"; ours).
  Grid: the strip's height H in half units 0 .. 2H-1; half units 2u and 2u+1 are unit u.
  Claims: a held wall in unit u on a side claims both half units of u for that side. A held wall of length zero
  in the strip's lower end whose plain end (the end that is no critical node) is the end vertex of a side claims
  half unit 0 for that side; in the upper end, half unit 2H-1.
  Both sides claim one half unit: the solve is not stuck (Kajetan, 2026-12-03). Held against held: the first side
  (a) stays. Held against an end piece: the held side stays. End piece against end piece: side a. What the losing
  side holds there is removed and counted, by kind and length.
  Wishes: a critical node pinned at a whole height q, 0 < q < H, wishes its side for half units 2q-1 and 2q.
  A half unit without a claim takes the side of the nearest claim or wish, counted in half units; on a tie the
  lower one; side a if there is none.
  Switches: where the two half units of one unit differ, the cut goes inside that unit (from a vertex inside the
  one side's edge to one inside the other's, as addendum 9's switch). Where two units differ at a whole height,
  as "Addendum 9, one change": inside the lower unit if it has no claim, else inside the upper, else at the whole
  height between pinned vertices, stuck if there is no room. Two critical nodes at one whole height on the two
  sides stays stuck: the numbers would not be valid.
- R3. A side is read without its spurs (ours). Where the walk round the strip's border runs out along walls of
  length zero and back along the same walls, that part is left out of the side. The walls stay and are left to
  Q5. A side that still passes a vertex twice is stuck as before.
- R4. Q4 does not take a wall from a critical node (ours; [R] Lyon's critical nodes do not move, and a node that
  is on no wall cannot be a node). The wall across which a cell with both sizes zero gives up its triangles is
  the first wall of its border that is not held, has another cell behind it and has no end at a critical node's
  vertex. If there is none: the first that is not held, has another cell behind it and leaves every critical
  vertex on it with a wall. If there is none: stuck ("a point cell with walls at critical nodes only").
- R5. A held wall on the side that is not kept is removed and counted; the solve goes on (Kajetan, 2026-12-03).
  Today that is the stuck reason "a held wall on the side that is not kept".
- R6. Q7's wording is corrected to the code, which the review found to differ: a vertex on the mesh border is a
  node if its number of walls is not 2 or it is a critical node. No change of behaviour.
- R7. Step T, border places are exact (ours). A node's place is its whole numbers, set as whole numbers. The
  vertices of a wall between two nodes get P3's even spacing rounded to multiples of 2^-20 of a cell, kept
  strictly increasing, computed once per wall and carried into both cells by the quarter turn and the whole
  shift, which are then exact in double precision. A wall with more vertices than such places between its nodes:
  stuck (counted).
- R8. Step T, P4 by joined midpoints (decided 2026-12-03). Where P4 splits a dividing edge, the triangles at it
  are split as in Q6's refinement (the midpoints of one triangle joined), not by a chain of single midpoints.
  [M, review] the chains were 18 deep with a factor of about 4.6 per level.
- R9. Step T, the floor and the repair, in two parts so that the larger one is built only if needed.
  Part 1: a map triangle is invalid if its area is zero or less (exact sign, as now) or the symmetric Dirichlet
  energy of the map from its surface triangle (lengths in cells) is above 1e20 ([R] Shen 2019's test and value,
  not tuned). Part 2, only if line T1f below fails on any solve after R7 and R8: in a cell with an invalid
  triangle, inner edges are collapsed until none is invalid and the vertices put back one at a time with every
  triangle valid, re-implemented from Shen 2019 (the reference code's licence is not checked and it is not used).
- R10. T1's verdict includes the three counters the review named (cells where P4 did not end, border vertices
  placed twice differently, border chains with a step of length 0).

### Lines, named now
- Z1: as addendum 9, unchanged, held clause included. Expected to fail wherever R2 or R5 removes a held wall; it
  stays reported as failed there.
- Z1b (new): Z1 without the clause on held walls. Reported beside it: held walls lost, by count, length and kind
  of loss, against the held total. No threshold.
- Z2, Z3, E1: unchanged.
- T1: as before, with R10.
- T1f (new): no invalid triangle by R9 part 1.
- T2 (new): every node at whole numbers exactly; every wall edge's two images the same to the last bit after the
  quarter turn and the whole shift; every border vertex on its rectangle's border exactly. Measured by the grid
  map check's counters "to the last bit", which exist.
- G (new): no solve that holds Z1b's clauses, Z2, Z3 or T1 in the committed manifests fails that line afterwards.
Sets: blade, `primitives`, `closed`; arms split, snap, mix10; every solve. Second route: the reviewer's reader and
grid map check as gate members, and after the runs a fresh reviewer whose task is to disprove, on the public sets
and the meshes with a border as well as the blade, including the author's edits to the reviewer's checkers.
The gate's manifests change with this; the change is committed as their diff, both versions reported.

### Stated now, before any run
- R2 will change the kept side on many strips (the review's trial: switches 24 to 129 on the blade), so cuts,
  carried walls and triangle counts will differ on most solves, not only where a wall was lost.
- I do not know that R2 keeps all 17 of the blade's lost walls. The trial kept 16 with one variant and the 17th
  with another; R2's half units are meant to cover both and have not been run.
- R1 removes one reason to be stuck. I expect the next one behind it on tori: the reading of a cell (Q7, `fit`)
  where a cell's border passes one layout point twice. If so that is a wall and is reported as one.
- T1f will fail before R8 on the triangles the review found (areas of 5e-16 to 7e-13 cells). Whether R8 ends
  that is not known. Shen 2019 gives no guarantee in floating point, so T1f can fail after part 2 as well.

### Rules of the game (anti-ratchet, as before)
Lines, sets, arms and rules are those above and are not changed after results. At most two fix-and-rerun rounds
per failing line, only for a defect of the code, each named. A failure of the method is a wall and is reported. No
new switch, tolerance or exemption after results. Every run is reported once. A reworded line is a new line with
a new name.

### Not in this addendum
The cost of Q6 (parked). Stage 0 and the torus hole in the validity rule. Stage II. A proof that step Z ends: none
exists for our order of operations, and Myles 2014's zero loops are not handled. Z3's blindness to a winding round
a marked point that is no cone. Steps S, O, X and line F.

### What would falsify the assumptions
- A solve where the side's total by R1 is not the strip's height although the numbers are valid.
- A lost held wall that R2 cannot keep and that no side could keep (then allowing zero on marked pieces has a
  cost that no rule of step Z removes, and the choice of 2026-12-06 comes back to Kajetan).
- A wall whose two images differ in the last bit under R7.

### Addendum 10, one change, 2026-12-06 14:50, before any code: one rule per run, and two measurements first
Asked (Kajetan): the kept-side rule should be tested "before anything happens"; the border places and the floor
should be tested beforehand. Addendum 10 as written runs all its rules together, so a failure could not be laid
at one rule. Changed, before any code:
- First, two measurements on the present results, with no rule of this addendum coded: (a) for R7, on every wall
  between two nodes, the number of vertices against the number of places a grid of 2^-20 of a cell offers there;
  (b) for R9, the test of part 1 (T1f) on the present maps.
- Then the rules one per run, each through the gate with its own diff: R2 with R5 first and alone (fixtures and
  blade; its first run is reported whatever it shows), then R3, R4, R1, then R7 with R10, then R8. R6 changes
  nothing. Whole public sets with all three arms are run after the last rule and wherever a rule's diff on the
  fixtures or the blade is not what the rule is meant to change.
- Lines, sets, arms and the rules themselves are unchanged.

### Addendum 10, R4 in its exact form, 2026-12-06, written with the code and before its first run
Q4 removes every wall between the cell and the cell that takes its triangles, not one wall, so R4 is applied to
that whole set. The cells behind the border's walls that are not held are tried in the order they are met round
the border. Taken is the first for which none of the walls to be removed has an end at a critical node's vertex;
if there is none, the first for which every critical vertex on those walls keeps at least one wall; if there is
none, the solve is stuck ("a point cell with walls at critical nodes only"). Kajetan, 2026-12-06 15:47: the one
blade wall R2 cannot keep is counted and the solve goes on (option 1); forbidding zero on such a piece in the
quantizer is noted for when stage II is opened.

### Addendum 10, R1 in its exact form, 2026-12-06, written with the code and before its first run
- Places are kept per (vertex, T-mesh edge): the vertex of an edge's first node has place 0 on it, of its second
  node the edge's number; a cut that ends at a whole height on a wall of edge e gets its place on e from the run it
  lies in. The two ends of a switch, which lies inside a unit, get the half place of that unit on their walls'
  edges; without that a side that was cut by a switch (after Q3) could not be read across the cut. Half places are
  not pins: they carry no layout point and no cut may end there.
- Reading: along the side, a wall that is a cut or whose edge has number 0 adds nothing; a run of walls of one
  edge must start and end at a vertex with a place on that edge, and inside it the height grows by the
  difference of places. A vertex gets a whole height, and counts as pinned, if it has a layout point and its height
  is whole; its layout point must be the strip's point at that height, else the solve is stuck ("a pin whose
  layout point is not its height's"). Other reasons to be stuck here: a run that starts or ends at a vertex with
  no place on its edge; places not in order along a run; a side whose length is not the strip's.

### Addendum 10, R1, fix round 1 (named), 2026-12-06, written before its run
First run of R1 [M]: the 11 other fixtures give the same output line for line; the torus fixture and, on `closed`
(split arm, step Z only), all 143 solves that were stuck on "one layout point at two heights" are now stuck on
"a strip whose ends cannot be read". R1 changed how heights are read and left the strip's two ends to be found by
layout points (addendum 9: "the two runs of zero walls that hold its points of height 0 and H"), which fails for
the same reason. A defect of the rule's coding against its own aim. Round 1: the lower end is the run of zero walls
that holds the vertex of the T-mesh node at which the strip's long side starts, the upper end the run that holds
the vertex of the node at which it ends (the cell's own corners; T-mesh nodes do not move while strips are
handled). Where layout points are told apart this picks the same runs as before. Stuck as before if either is
not exactly one run or both are the same run.

### Addendum 10, R1, fix round 2 (named, the last), 2026-12-06, written before its run
Round 1's run [M]: no change; the torus fixture is still stuck on "a strip whose ends cannot be read". Looked at
[M]: the strip (cell 43 of that solve) is one unit long, both ends are one layout point, and the T-mesh node at
the end of its long side is a corner of the cell twice, so its vertex lies on both end runs and round 1's test
finds two runs for the upper end. Round 2: an end is found by its walls, not by a vertex. The lower end is the run
of zero walls that holds a wall of a T-mesh edge of the cell's side before the long side, the upper end the run
that holds a wall of an edge of the side after it. If no wall of those edges is left on the strip's border, the
run that holds the corner node's vertex (round 1). Stuck as before if either is not exactly one run or both are
the same run. This is the second and last round for R1; what is stuck after it is a wall.

## Addendum 11, 2026-12-06 17:00, before any code: the four failures that can be fixed, and a test for the fifth
Asked (Kajetan, 16:53): "Do a test for the last rule, and fix the 4 failures". Grounds: the tests of
`2026-12-06-why-the-failures.md`. Prior art: as addendum 10 (the same notes and texts; nothing new read). One rule
per run through the fast gate, then the blade and `closed`; lines, sets and arms as addendum 10; anti-ratchet rules
as before. Every rule below is written here before its code.
- S1. A switch at a whole height makes its own pin ([R] Lyon 2019, operator 2: where no node is at the matching
  place, one is made by splitting the arc). Replaces addendum 9's "both must be pinned, else stuck". On a side
  that has no vertex pinned at that height, the lowest free vertex of that side between the neighbouring pins and
  above all earlier cuts is pinned there (layout point, height, place on its edge), the side's edge being split if
  there is none, exactly as for the end of a cut.
- S2. Z2 is tested as addendum 8 defines it: "there must be one assignment". The reading's places are tested
  first. If they fail, cells whose places can be turned so that their corners stay on nodes (by half the border,
  and by a quarter if the cell is square) are turned one at a time, and a turn is kept if it lowers the number of
  failures, until nothing fails or no turn helps. What passes satisfies Z2 in full; the search can miss an
  assignment that exists, and then Z2 is reported as failed. Reported: cells turned. Step T uses the places that
  passed.
- S3. The kept side at a strip's ends is decided by cells (replaces R2's claim by the piece's plain end; the rest
  of R2 stays: half units, held units, wishes, switches, what happens when both sides claim). For every held wall
  of length zero in a strip's lower end, B is the cell on its far side, and A and D are the cells across the first
  wall of side a and of side d. Keeping side a sends the strip's triangles there to D, keeping side d to A. If
  A = B and D is another cell, side a claims half unit 0; if D = B and A is another cell, side d claims it; if
  neither is B there is no claim; if both are B the wall cannot be kept by this strip and is counted. The same at
  the upper end with the sides' last walls and half unit 2H-1. Grounds [M]: in twelve forced runs a held wall
  stayed exactly when the cells on its two sides differed after the handovers.
- S4. Step T, rule R8 of addendum 10 in its exact form: all inner edges with both ends on one side of the cell are
  split in one round, each at its midpoint, and every triangle is cut by the midpoints on its edges with those
  midpoints joined (one, two or three of its edges split: 2, 3 or 4 triangles). No new inner edge then has both
  ends on the border, so one round ends it. With it R10 (T1's verdict names its three counters) and line T1f as a
  gate member (`tmesh_floor.py`). R7 (exact border places) is not one of the four failures and stays for later.
- Test for the fifth failure ("a strip whose end is in two pieces"), a trial and not a rule: the solve is run with
  its zero cells handled in other orders (reverse order and twenty random orders). If it passes Z1, Z2, T1 and
  the reviewer's reader under some order, the failure belongs to our order of handling and not to the numbers.
  A faithful copy of the paper's order (zero arcs before zero cells) would need step Z rewritten and is not
  attempted.

## Addendum 12, 2026-12-07 08:30, before any code: step Z rewritten in the paper's order, and the floor's reference
Asked (Kajetan, 08:07): "Do the rewrite. About the floor reference, if it doesnt make a significant difference,
stick to ours, if it can result in some unexpected consequences later on, do the paper version instead."
Grounds: `2026-12-06-why-fourth-and-fifth-reread.md`. Prior art: Lyon 2019 section 6.1 read again today from the
text of 1 Dec (the three operators, "Operator Implementation", proposition 6.1); Shen 2019 section 3.1 as read
yesterday; nothing else opened. What follows is the paper's order and its shortest paths in our formulation
(triangles and walls, addendum 7); where a rule is ours and not the paper's it says so.

Rules.
- N1, order ([R] Lyon 2019: a zero cell is collapsed only once its zero arcs are). Step Z runs: (0) cells of size
  zero both ways, by rule R4 as now; (1) every stretch of length zero between two nodes is contracted (Q5, as
  coded); (2) the zero strips, by index, each followed by the contraction of the zero stretches it made (its
  cuts). No strip is read while a wall of length zero that is not held lies on its border; if one does, the
  solve is stuck with that reason.
- N2, a zero arc is a point ([R] the end state of 6.1). When a node is moved onto another, the moved node's
  place on every T-mesh edge it had goes to the node it was moved onto, and its pin is dropped. The walls of a
  contracted stretch that are not held take the T-mesh edge of the wall that took the stretch over. A run of
  zero walls that are not held and that meets a positive wall at a vertex that is no node (a cut or switch after
  its pieces are handed over) takes that wall's T-mesh edge, and the run's far end gets the near end's place.
  Held walls of length zero keep their kind and stay walls (Kajetan's decision on marked pieces stands).
- N3, shortest paths ([R] "Operator Implementation", for operators 1 and 2; for operator 3 it is ours). A chain
  is a path of walls of one T-mesh edge between two anchors; an anchor is a node or a vertex where walls of two
  T-mesh edges meet. After the contractions that follow step 0, step 1 and each strip, every chain that holds a
  wall an operator made, moved or relabelled, or that bounds triangles an operator handed to another cell, and
  that has no held wall and does not lie on the mesh's border, is replaced by the shortest path over mesh edges
  between its two anchors through its two cells (their inner edges and the chain's own walls; touching no other
  wall; leaving and reaching its anchors next to the chain's own wall). The triangles between the old and the
  new path change cell. A chain with one cell on both sides is replaced only if one of its ends is free. Places
  and pins of vertices that leave the chain are dropped. Chains no operator touched keep their traced path.
- N4, a strip with point ends (ours; the paper needs no reader). The strip's lower end is the one vertex of its
  border whose pin is the layout point of height 0, its upper end the one whose pin is that of the top height;
  if either is not exactly one vertex the solve is stuck ("a strip whose ends are not two points"). Side a is
  the border from the lower to the upper end, side d the rest, read downwards. Heights, held units, wishes, half
  units, switches, cuts and handovers are as coded (Q1 to Q3, R1, R2, S1). Removed: the reading of ends by their
  zero walls (R1's two fix rounds), spurs (R3), end claims (S3).
- N5, held walls of length zero at an end (ours; replaces S3). A held wall of length zero that lies on a side at
  height 0 claims the first half unit for its side, at the top height the last half unit. If the other side
  claims the same half unit, the first side is kept and it is counted, as R2 does for held units.
- N6, what is not changed: R4 (point cells), R5 (a held wall on the side that is not kept is counted, not
  stuck), S2 (Z2 over turns), step T with S4, the three arms of step E.

Lines. Z1, Z2, Z3, T1, T1f and G as before, G against the per-solve results of commit `5cd10a1d` (split arm:
the logs of 6 Dec; blade: its gate manifest). New:
- Z4. After step Z no wall of layout length zero is left that is not held. Counted per solve.
- T1s. Shen 2019's test: a map triangle fails if its area, taken exactly from the stored doubles, is zero or
  less, or if its symmetric Dirichlet energy against an equilateral triangle of area (cell area / triangles of
  the cell) is above 1e20.

The floor's reference, decided now. T1f (against the surface triangle) and T1s are both computed for every map
triangle of the three sets, before the rewrite (commit `5cd10a1d`) and after. If there is a triangle that fails
T1s and passes T1f on any set at either commit, ours can pass a triangle that is too thin for floats, and the
gate's line becomes T1s, with T1f still reported as a measure of distortion. If every triangle that fails T1s
also fails T1f, the line stays T1f and T1s is reported. Nothing else decides it.

Arms and sets. Development: the twelve fixtures of the fast gate only. Test: the blade under the whole gate
(three arms), `primitives` and `closed` on the split arm, every solve, once, at the commit that freezes the
code; then the whole gate on the two public sets if the machine allows it within the day (said plainly if not).
One comparison arm, declared now and reported whatever it gives, not the rule: `--reembed all`, N3 applied at the
end to every chain without a held wall (yesterday's trial on top of the rewrite).

Anti-ratchet, as before: nothing above is changed after a test run; a failure of the method is reported as a
wall; a code defect found by the test run may be fixed in at most two named rounds per failing line; no switch,
tolerance or exemption is added after results; every test run is reported once.

What may go wrong, said before running: (a) step 1 may be stuck where the old order was not (a node that cannot
move, no path, a stretch from a node to itself); (b) N3's scope is neither of yesterday's two trials (all chains:
645 of 645; only chains with a zero wall: `prim_cone` fails), so the floor's count is not known in advance;
(c) chains with a held wall keep their path, so a marked line that folds back can still squeeze a piece;
(d) the reviewer's reader and the damage controls were written for the old order and may need their own fix.

## Addendum 13, 2026-12-07 15:00, before any code: receiver first (step Z), Shen's repair (step T)
Asked (Kajetan, 13:37): "Do it, those are the only ways." Grounds: `2026-12-07-results-addendum-12-rewrite.md`.
Prior art, from today's re-reading (texts of the PDFs; what was opened is in the results note): Myles 2014,
section 7.2, puts vertices of extended valence below 3 outside proposition 4 and resolves what cannot be
collapsed by inserting cones; no held paper gives a procedure for a zero cell merged into the cell that
surrounds it, so V1 is ours. Shen 2019, section 3.2 and algorithms 1 and 2, is the source of W1 to W3. QEx
(Ebke 2013) sanitizes and uses exact predicates, so the extractor needs less than our floor; the line is not
changed for that.

Rules.
- V1, receiver first (ours). Before a zero strip is handled, every zero strip not yet handled that lies across
  both of its sides (behind a wall of side a and behind a wall of side d) is handled first, lowest index first,
  each by this same rule. A strip that is already being waited for is not waited for again (counted). The
  order is otherwise by index, and everything else of addendum 12 stands.
- W1, when (R9 part 2 of addendum 10). After a cell's map is solved (P4, S4, Tutte's map), if any of its
  triangles fails T1s, the cell is repaired by W2 and W3. The repaired map replaces Tutte's only if every
  triangle of the cell then passes T1s; otherwise Tutte's map stays and the cell is counted as not repaired.
- W2, simplification ([R] Shen 2019, algorithm 1). The failing triangles are tagged. Inner edges of tagged
  triangles are collapsed (an inner vertex onto the edge's other end, which may be on the border) wherever the
  link condition holds and every triangle that changes passes T1s afterwards. If failing triangles remain, the
  triangles next to tagged ones are tagged too, and so on, until none fails or one inner vertex is left, which
  is then put at the mean of the border vertices. Border vertices never move.
- W3, insertion ([R] algorithm 2; the smoothing is ours and simpler). The collapses are undone in reverse order.
  A vertex put back starts at the vertex it was collapsed onto and is moved toward each vertex of its ring and
  each midpoint of its ring's edges by a backtracking line search (factor 0.8, at most 75 steps) until the
  triangles round both vertices pass T1s; of the positions found, the one with the lowest highest energy is
  taken. Then 10 rounds of smoothing over the two vertices and their rings; if no position is found, 50 rounds
  and one more try, and if that fails the repair of the cell has failed. Smoothing (ours, not Shen's Newton
  step): a vertex is moved toward the mean of its ring by the same line search, and the move is kept only if
  its triangles pass T1s and their highest energy does not rise.
- Not changed: T1s as the floor's line, T1 (areas taken exactly), every rule of step Z.

Lines. Stuck, Z1, Z2, Z4, T1, T1s, T1f and G as in addendum 12; G against the per-solve files of `fac87186`.
Reported, not gated: cells repaired, cells not repaired, vertices collapsed and put back; critical nodes with two
walls or fewer.

Arms and sets. Development: the twelve fixtures; for W, since no fixture cell fails T1s at 1e20, also the
fixtures with the limit set to 1e10 (`--floor 1e10`, trigger and test alike). Test, once, at the commit that
freezes the code: the blade, `primitives` and `closed`, every solve, split arm, with `tmesh_runs.py`; and the
blade under the whole gate. One stress arm declared now and reported whatever it gives: the three sets with
`--floor 1e10`, to run W on many more cells than fail at 1e20.

Anti-ratchet as before. What may go wrong, said before running: (a) V1 rests on one solve and may wait in a
circle or change other solves' results; (b) W's smoothing is not Shen's and may not lift a corner of 15 degrees
far enough; (c) W is slow in Python, so it runs only on failing cells; (d) a repaired map is valid by the same
test that judges it, so a fresh check of the repaired cells with separate code is owed (the reviewer's grid
map check reads the same maps and is run).

## Addendum 13a, 2026-12-07, during development and before any test run: W2 and W3 corrected to the paper
Why. Addendum 13's W2 and W3 departed from Shen 2019 in three places, and a self-test written for this
(`tmesh_repair.py`: nested triangles, on which Tutte's map is exponentially small) showed each departure
breaks the method: with them the repair ended on no nested cell of 30 levels or more. No test set was run
with the result read: one whole-set command was started by mistake while wiring the switches (43 solves of
`closed`), stopped, and its output deleted unread. The stuck solve that V1 was written for was run once with
V1 before this addendum (it passes); that solve is in `closed`.

Changes, each back to the paper (read today from the PDF's text: algorithm 1, the text on stages 1 and 2,
definition A.6, figure 5's caption, the paragraph on local smoothing):
- W2. An edge is collapsed if both its ends are inner vertices and the link condition holds; the triangles
  the collapse makes are not tested (13 tested them, so nothing inside a failing region could be collapsed,
  and it let a vertex go onto the border, which definition A.6 excludes). Ours, since the paper does not say:
  of the two ends, the one goes whose removal leaves the lower highest energy. Ours, since a cell here can
  have chords and the paper's mesh cannot: when the whole cell is tagged and nothing can be collapsed, the
  inner vertices of failing triangles are smoothed (50 rounds), and if that does not do, put at the mean of
  their rings and smoothed again (the paper: one inner vertex is left and goes to the mean of the border).
- W3. Of the vertex put back and the vertex it was collapsed onto, the one that moves is the one whose
  triangles span the smaller angle at their common place (figure 5: the fan under a half turn); 13 always
  moved the vertex put back, for which no ring direction need be valid. Smoothing is one Newton step per
  vertex on the symmetric Dirichlet energy of its triangles against the equilateral reference, with the line
  search of 0.8 and 75; a step is kept if that energy falls and the triangles pass (where they failed before:
  none fails worse). 13's smoothing moved a vertex toward the mean of its ring, which is the direction of
  Tutte's map and closes a small region further. Still not the paper's: it uses that energy for failing
  triangles only and each other triangle as its own reference. After a failed insertion the whole cell is
  smoothed 50 rounds and the insertion tried again, at most 4 times (the paper: until a place is found;
  13: once).
- W1, added. A triangle with two border vertices cannot have an energy below s^2 + 1/s^2 + 2, s its border
  edge over the reference edge (one singular value of the map is at most s, the other at least s), and one
  with three border vertices has the energy it has. Where that is above the limit, no place of the inner
  vertices repairs the cell: W2 and W3 are not run and the cell is counted as "not repaired: the border alone
  puts a triangle above the limit". The outcome is the one 13 gives such a cell (Tutte's map stays).
- Development. No fixture cell fails at 1e20, and none at 1e10 either (highest energies 8.7e9 and 1.3e8), so
  13's development arm was empty. Used instead: the nested self-test at 1e20, and the fixtures with the limit
  at 1e6, 1e4 and 1e3. The stress arm of the test stays at 1e10, as declared.

Not changed: V1, the lines, the sets, the arms, the stress arm, the anti-ratchet rules. Risk (b) of 13 is
replaced: the smoothing now follows the paper's energy; what may still go wrong is a corner whose triangles
have two border vertices each, which the border bound would then report.
Prior art: Shen 2019 only, as above. The bound s^2 + 1/s^2 + 2 is a two-line consequence of the energy's
form; not looked for in the held papers.

## Addendum 14, 2026-12-07 18:45, before any code: the repair chooses its limit (W4), nodes on whole numbers (R7a), another order when stuck (V2)
Asked (Kajetan, 16:26 and 18:32): the repair's working limit chosen by the algorithm, the line staying at 1e20;
the border places; "Do those first 2" (this bundle, then the order-free step Z, which gets its own addendum).
What is known already, and from where: the probe `repair_ladder.py` (after the report of addendum 13) looked
at the two repaired cells of `closed`, which are test data; the reviewer's shuffles looked at the solve that
was stuck. So W4 and V2 are written knowing those three solves. Nothing else of the sets was looked at.

Rules.
- W4 (ours). Trigger as in W1: a cell is repaired only if a triangle fails T1s at the line's limit (1e20, or
  the stress arm's). The cell's own floor is the highest of `border_bound` over its triangles (addendum 13a).
  After a repair at the line's limit has ended, the repair is run again from Tutte's map at the limit divided
  by 100, then by 100 again, and so on while that limit is above the cell's own floor; the lowest limit at
  which the repair ends is kept, and the first limit at which it does not end stops the descent. Then the
  whole cell is smoothed (W3's smoothing, at most 200 rounds, at the kept limit); the smoothed map is taken
  only if every triangle passes the kept limit. Reported per repaired cell: its own floor, the kept limit,
  the highest energy after. No line on how close to its floor a cell must come.
- R7a (ours in step T; the rest of R7 is left to Ebke 2013's truncation at step X). The place of the last
  vertex of a stretch between two nodes is set from the whole numbers and not computed as a proportion, so
  every node is at its whole-number place exactly, from either stretch that ends at it. Nothing else of the
  spacing changes.
- V2 (ours). When step Z is stuck, it is run again from the start with another order of the strips: by
  index, then reversed, then six shuffles with seeds 2 to 7 (Python's `random.Random(seed).shuffle` of the
  index list). The first order that ends is the result. Eight orders stuck: the solve is stuck. V1 stays.
  The controls that damage a state before the run use one order only, so that a second order cannot hide a
  damage that makes the first one stuck.

Lines.
- V2s (hard): no solve is stuck after V2. Reported: how many solves needed another order, and how many orders.
- T2 (hard): in every cell, every node's place is exactly its whole numbers, and along every stretch the
  places go strictly forward. With the side's own coordinate set as a constant this makes the stored border
  polygon convex (weakly) exactly. Measured once on the fixtures before R7a is coded, as the control that
  the counter can fail.
- Z1, Z2, Z4, T1, T1s as before. G: no solve that held a line at `023f87bf` fails it now.

Test, once, at the frozen commit: blade, `primitives`, `closed`, every solve, split arm (`tmesh_runs.py`),
G against the `*_v1w.jsonl` files; the blade under the whole gate. R7a moves one node per cell by an ulp or
two, so members that print numbers of the maps may change in their last digits: every changed member is
listed with what changed. Stress arms, declared now: (a) the limit at 1e10 on the three sets, for W4;
(b) the first order not the index order, for V2, since in index order no solve is stuck and V2 would never
run: first order 2 on `closed` and the blade, first orders 1 and 3 on `closed`. `primitives` is not run in
(b) (no solve of it was ever stuck in any order tried). In (b) every solve that ends must hold Z1, Z2, T1,
T1s as in index order, and the quads must be the quantizer's.
Development on the twelve fixtures and the nested self-test, with lower limits as in 13a and with
`--first-order`. At most two named fix rounds for code defects. A method failure is reported as one.

Risks, said now: (a) V2 is a net, not a proof: 0.38 per order on the one known solve gives about 1 in 900
after eight orders if orders were independent, which they are not; (b) two orders can end in different
embeddings of the same layout, so results downstream may depend on which order ended (reported: none on the
three sets in index order); (c) W4 costs up to nine repairs for a cell whose floor is low; (d) a cell kept at
a low limit was repaired with more collapses, so more of its inner vertices moved than at 1e20.
Prior art: Ebke 2013 section 3.1 (truncation) for what R7a leaves out; Heistermann 2023 appendix A says the
result of its own collapses depends on the order and gives no rule; W4 and V2 not found in a held paper
(the reviewer's keyword search of today for V1 covers "order"; none for a descending limit).

## Addendum 15, 2026-12-08 11:30: lanes for the research work (Kajetan: "3rd has to change as well")
Until now every change paid the whole ritual: addendum, fixtures, three sets, the blade's whole gate, stress
arms, a reviewer, a note; about 2.5 hours for a one-line fix. From now the work to be done decides the lane:
- P, probe. Measures or reads; the pipeline is not changed. No addendum. The result is labelled unconfirmed
  and goes into the session note.
- D, defect or tool. The plan already says what the code should do, or only a tool or a report changes. No
  addendum; one line in the session note. Test: the fast gate and the blade in the split arm (about 6
  minutes). If a line moves that the fix was not for, the change is lane R.
- R, rule. A new or changed rule or line. Addendum before code, fixtures, frozen commit, then the three sets
  once in the split arm (two processes side by side, about 18 minutes), line G. A stress arm only where the
  rule cannot run in the main arm. The blade's whole gate only when the rule changes what step Z keeps
  (walls, cells, the reading); otherwise the fast gate.
- M, milestone. A step declared done, or a claim that leaves the branch (a professor, a PR): snap and mix10
  arms, the whole gate on every set, second routes, a fresh disprover.
- A new step is built on the fixtures and the blade first, at lane D's speed; its lines are set, by an
  addendum, once it runs end to end.
- One fresh reviewer per milestone or per day's headline claims, not per addendum.
Not changed: an addendum before code for every rule; no line, set or arm changed after results; at most two
named fix rounds; a method failure is reported as one; the labels [M], [C], [I]; "what would falsify" and
"what I did not re-check" at the end of every note.

## Addendum 16, 2026-12-08 11:30, before any code: a thin slice to the end (steps S, O, X)
Asked (Kajetan, 11:28): "Go for the thing slice first." Purpose: one quad mesh out of this path for every
solve, to learn which of the open points of steps Z and T matter downstream. Thin means:
- S, thin. No solver unknowns. The cells' maps are written out as one triangle mesh with a place in the plane
  per triangle corner: the mesh after steps E, Z and P4, each triangle with the corners of its own cell's map.
  Two triangles of different cells then differ across their common edge by a quarter turn and a whole shift,
  which is what the extractor asks for.
- O, thin: none. The map of step T goes to X as it is.
- X, thin: Ebke 2013's extractor as vendored (`thirdparty/libQEx`, C interface `qex_extractQuadMesh`, vertex
  valences not given), through a small driver. None of the product's cleanup after extraction.
Lines, named now, for the slice only:
- S1t (hard): every triangle of the mesh after Z is in the written mesh once (P4's pieces for the triangles it
  cut); the written mesh is edge-manifold with the Euler characteristic and the border loops of the mesh it
  came from; across every edge between two triangles the two images of the edge differ by a quarter turn and
  a shift whole within 1e-9.
- X1 (hard): the extractor returns a mesh; its quads are the quantizer's (`tq_implied_quads`); it is
  edge-manifold with the Euler characteristic and border loops of the triangle mesh.
- X2 (reported; this is what line F will be read from once O and the cleanup are in): quads with a corner
  turned against the face (`metrics.folded_faces`, the count the product's arms were measured with), per
  solve and summed over the blade's 20 solves. For orientation only: R1 has 112 there, the best product arm
  42, and line F passes at 20 or fewer; the slice has no optimisation and no cleanup, so this is not F.
- Not measured in the slice: the length of marked lines followed.
Built on the fixtures and the blade (lane D speed); then the three sets once in the split arm, index order.
Stated now: I expect S1t to hold once the code is right; for X1 I expect the quad count to be exact where the
map is valid, and I do not know what the extractor does with the cells that pass the floor narrowly or with
wall edges whose two sides differ in the last bits (its truncation is meant for those). For X2 I expect few
folded quads but thin ones where step T's triangles are thin.
Prior art: Ebke 2013 for X; S, thin, is the input format the extractor documents.
