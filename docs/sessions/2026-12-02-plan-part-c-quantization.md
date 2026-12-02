# 2026-12-02 · Claude (cloud thread) · PLAN: part C, quantization of the T-mesh (written before any code)
- Asked (Kajetan): "perfect, lets move to part C's plan". Standing rules: no ratchet, no running in circles,
  results and whys all listed, match the paper where it is confirmed to work.
- Source: Campen, Bommes, Kobbelt 2015, sections 5.2, 5.3, 6 and 9, re-read from the PDF today (text of pages
  4-8 and 10-12; page 5 viewed with its inset; figures 5 and 6 seen in Kajetan's screenshots). Lyon et al.
  2019, section 5, for the wording of the test. No code exists yet for this part.

## What part C is
Input: the T-mesh of part B (after addendum 2), with each edge's length in the map before rounding, in cells
("ideal length"). Output: one whole number x >= 0 per T-mesh edge, such that
- every cell stays a rectangle: its opposite sides sum to the same number (consistent);
- no two critical points fall on one grid point, and no critical point falls onto a marked line or border it
  does not lie on (valid);
- the numbers are close to the ideal lengths.
Part C produces numbers only. No map and no mesh comes out of it; that is part D. Outputs of a run do not change.

## Construction, as in the paper
1. T-mesh for quantization. Part B's graph has nodes that the paper's T-mesh does not have: mesh vertices
   along held lines, and points where two paths met head-on. Chains of arcs through such two-armed straight
   nodes are merged into one edge. Not merged: a node where a held stretch ends and a path continues (the end
   of a held line with a cone, 479 on the blade's 20 solves). The paper has no node there; we keep it because
   the test has to know where the marked line ends. Both pieces lie on the same sides of the same cells, so
   the solutions are the same.
2. Critical points: cones; corners and crossings of held lines; every added start point (the ends of a held
   line without a cone, the one on a closed held ring, the one on a piece without cones, see M1). Critical
   edges: held edges on a map line, borders included. T-junctions and the reduced line ends are not critical.
3. Consistency (5.3): per cell two equations, sum over side 0 = sum over side 2, side 1 = side 3.
4. Graph D (6.2, figure 6): two nodes per T-mesh edge, one per crossing direction; an arc from every edge on
   one side of a cell to every edge on the opposite side. A generating vector is a circuit of D: +1 on every
   edge it crosses (2 if crossed both ways). With borders (9.2) also a path from a border edge to a border
   edge. The one used through a chosen edge is the cheapest by the weights below (Dijkstra).
5. Weights (6.2), eta = number of edges, d+ = ideal - x for adding, d- = x - ideal for subtracting:
   1/(d+1) if d >= 1; eta/(d+1) if 0 <= d < 1; eta^2 (1-d) if d < 0; subtracting from an edge at 0 is barred.
6. Stage I (6.3): start from all zeros; while an edge is at 0, take the zero edge of least weight and add the
   cheapest generating vector through it. Ends with every edge at 1 or more.
7. Stage II (6.3): take the edge and sign of least weight, build its vector, apply it tentatively; keep it only
   if the result is valid and the sum over edges of (x/ideal - 1)^2 went down; otherwise try the next edge by
   weight. After a kept step start again from the least weight. Stop when no edge gives an improvement.
8. Validity test (5.2), applied to every tentative step of stage II. For each critical point: the set of cells
   at distance zero from it in the current numbers is collected by going from cell to cell across every edge
   that contains the point; the quantization is invalid if another critical point, or any point of a critical
   edge the start does not lie on, sits on that point. This is the paper's region P0, collected cell by cell
   instead of path by path; the result must be the same and line C3 checks it with separate code that walks
   paths as the paper describes.

## Rules of my own (not in the paper), stated now
- M1. A piece without cones has no critical point in the paper, so nothing stops a ring thinner than half a
  quad from being given circumference 0 (0 is then closer to its ideal than 1). The added start point counts
  as critical, and a straight run of zero edges from a critical point back to a critical point, itself
  included, is invalid. Effect: every closed straight loop through a start point keeps length 1 or more.
- M2. A subtraction that would take any edge below 0 (a vector with a 2 on an edge at 1) is rejected.
- M3. Solves whose T-mesh failed B1 (cells next to a border off the map's lines) are not quantized; counted.
- M4. A cap of 200 x eta kept steps in stage II, as a guard only: reaching it is a failure of line C5.

## Lines (the same for every set; set before any code)
- C1 consistent: for every cell both pairs of opposite sides have equal sums. Recomputed from the dump by
  `tools/bench/tmesh_check.py`, code separate from the quantizer.
- C2 every x is a whole number >= 0.
- C3 valid: the separate checker, walking paths from every critical point as section 5.2 describes, finds no
  critical point and no point of a critical edge at (0,0), and no zero loop (M1).
- C4 after stage I every edge is 1 or more (the paper's claim that a circuit exists through every edge).
- C5 stage II ends by itself, below the cap.
- C6 every `out.obj` byte-identical with and without the switch.
- C7 the tracer's numbers are unchanged by the export this part needs: paths and cells per set equal those of
  `2026-12-02-results-part-b-line-ends.md` (blade 6,152 and 5,226; primitives 18,912 and 14,450; closed 17,874
  and 14,152).
- C8 built-in cases with known answers, `tests/tmesh_quantize_test.cpp`: cube with ideal 3 per edge gives 3
  on all twelve; a block of 2 x 3 x 5 gives 2, 3, 5; flat torus of 4 x 4 gives periods 4 and 4; cube with
  ideal 0.4 per edge gives 1 on all twelve (cones must stay apart); torus with ideal periods 0.3 and 5 gives
  1 and 5 (M1); open cylinder with held borders, its two added start points above each other, ideal 6 around
  and 2.4 high, gives 6 around on both borders and 2 high (9.2).
Verdict per set: PASS if C1-C6 hold for every quantized solve and C7, C8 hold. FAIL otherwise. No middle verdict.

## Reported with no line (and why no line)
Quality cannot be judged without a mesh, and any threshold I set now would be a guess.
- The sum of (x/ideal - 1)^2 after stage I and after stage II (it can only go down, so it is not a test).
- Quads implied (sum over cells of width x height) against the map's area, per solve and per target.
- Edges at 0, the largest x/ideal, kept and rejected steps, time.
- Every closed straight loop with its length: how many are shorter than 3 (see "to weigh" below).
- From existing data, for context only: how many cones the present rounding puts on one grid point on the same
  blade runs (`tools/bench/cone_collapse.py`); the quantization has none by C3.
Stated now: I expect implied quads above the target at the coarsest targets, because cones closer than one
cell are forced apart. No number is predicted.

## Sets, runs, order
- Blade (`axe`) with the part A substitutes and `continuous_retarget=1`, as in part B; `primitives` and
  `closed` with defaults plus `continuous_retarget=1`. Plain + 5 replicates. Switch: `tmesh=1` plus
  `tmesh_quantize=1`. The dump for the checker is written into each run's `stages.jsonl`.
- The three models once, reported, not in the pass line.
- Order: the built-in cases (C8) first; then the blade; then the two public sets; then the models.

## Rules (anti-ratchet)
- Lines, sets and the list in C8 are not changed after the first result. A line that fails is reported as failed.
- At most two fix-and-rerun rounds per failing line, only for a defect in the code, each one named in the
  results with what was wrong. A line that fails for a reason in the method is a wall and is reported as one.
- No new switch, tolerance or exemption after results. No solve dropped; unquantized solves are counted by cause.
- Every run is reported once. A fresh worker tries to disprove the verdict with its own checker before it is
  called final.

## Collisions with earlier tests
- Part B's lines and results stand; C7 guards them. Nothing here touches parts A, the thin-part floor or the
  marked-line policies.

## To weigh (for Kajetan; none of it blocks the start)
1. Validity only keeps things apart by 1. A ring of circumference 1 is a valid map and a useless mesh. Dragon
   Flail's rings are this case. The paper has no rule for it; a floor of 3 or 4 around every closed loop would
   be one more rule of ours. The plan only counts such loops; whether to add the floor is decided on that count.
2. Part C cannot show fewer folded faces. The first fold numbers come after part D.
3. Lyon 2021's one-sum-per-path rule and the flow solver of 2023 are left out on purpose: the plan follows the
   2015 method as written. Both stay possible later, as a faster check and a faster solver.

## What would falsify the plan's assumptions
- Stage I leaving an edge at 0 on a T-mesh that passed part B (C4): the paper's existence claim would not hold
  for our T-meshes.
- The two validity tests (cell by cell, path by path) disagreeing on any solve (C3).

## Addendum, 2026-12-02 13:40, before any code: M2 after Kajetan's question
Asked: "M2 - are we sure that this is the correct call, and further iterations will not fix it?"
- What cannot change: a number below 0 is never kept, not even for one step. A negative edge is an inverted
  cell; the paper works only in x >= 0 (its equation 5), and its validity test relies on it (the region at
  distance zero is connected only because cells have non-negative size).
- What was too weak: plain rejection. The step is retried anyway after every kept step, with the numbers as
  they are then, so it is not lost for good. But in the SAME state a second-cheapest strip through the same
  edge, one that does not cross an edge at 1 twice, may exist and plain rejection never looks for it.
- M2, replaced: when the cheapest strip through the chosen edge would take an edge f below 0, f is barred
  for this search and the cheapest strip is searched again; repeated until a strip is found or none exists
  (each round bars at least one more edge, so it ends). If the edge that would go below 0 is the chosen edge
  itself (it is at 1 and every strip crosses it twice), the step is rejected. This is the paper's own rule for
  edges at 0 (no subtraction through them) carried one step further.
- Reported, no line: how often the first strip was refused for this reason, and how often a later one was kept.
  The paper calls entries of 2 rare; the count shows whether that holds for our T-meshes.
- Not covered by this, and not specific to M2: a pair of steps that is good together while the first alone is
  refused. That is the greedy method's known limit (the paper says so); the 2023 flow solver is the answer to it.
