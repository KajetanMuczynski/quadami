# 2026-12-06: why the fourth and fifth failures fail, after re-reading the papers

Experiment branch `exp/guide-ring-cycles`, no PR. Asked (Kajetan, 21:50): "I want to know why the 4th and 5th
failed, re-read papers as well, we could have missed something". Builds on `2026-12-06-results-addendum-11.md`.
Probes and trials: `tools/bench/review/2026-12-06-failures/` (`why_zero_walls.py`, `trial_reroute.py`,
`trial_order.py --arcs-first`). Nothing here is a rule; no line of the plan is changed. Labels: [M] measured,
[C] checked by a second route, [I] inferred, [R] read in the paper today.

## What was opened today, and how
| Paper | Opened | Part |
|---|---|---|
| Lyon 2019 | the PDF, pages 8 to 10 viewed as pages; appendix A.3 from the text of 1 Dec | section 5.2.1 end, 6, 6.1, 6.1.1, the three operators, "Operator Implementation", proposition 6.1, corollary 6.3, 6.2 |
| Shen 2019 | text extracted from the PDF today | sections 1, 2.1, 2.2 (part), 3.1, 3.2, algorithms 1 and 2, limitations. Appendix A (the proofs) not re-read |
| Heistermann 2023 | text extracted from the PDF today | end of section 4 and appendix A (figure 19's caption; the figure itself not seen) |
| Myles 2014 | text extracted from the PDF today | the zero-chain collapse, propositions 3 and 4 (their proofs are in a supplement we do not hold) |
| Finnendahl 2023 | text extracted from the PDF today | figure 1's caption, the passages on borders (only searched for and read around the hits) |
| Lyon 2021, Campen 2015 | the text files of 1 Dec | the two passages on re-embedding and on the map per cell (Lyon 2021 section 6 start; Campen 2015 section 7.1.1) |
Not opened: Floater 2003 (its theorem is quoted from the note of 3 Dec), Pietroni 2021, the others of the register.

## What the papers say that bears on the two failures [R]
1. Lyon 2019, 6.1: a cell of layout area zero must have area zero on the surface too, or no one-to-one map
   exists. The end state is: every zero arc embedded onto a point, every zero cell onto a curve or point.
2. Lyon 2019, "Operator Implementation": in the zero-arc collapse and the zero-cell split, the paths of the arcs
   that are embedded again are **shortest edge paths (Dijkstra)** between their two vertices, not crossing or
   touching other arcs, with a few edge splits where no path exists.
3. Lyon 2019, operator 3: a simple zero cell is collapsed **only once its zero arcs are collapsed**, by giving
   one of its two non-zero arcs the embedding of the other. One choice per simple zero cell; nothing in the
   paper changes the kept arc inside a simple cell (our "switch" is ours).
4. Lyon 2019, 6.2: each cell is then mapped by Tutte's map; nothing is said about floats.
5. Shen 2019, 2.1 and 3.1: the minimum area of Tutte's and Floater's maps can be exponentially small in the
   number of vertices; this "large variation of scale" is named as why the map fails in floats (80 of 2,718).
   A triangle counts as invalid above 1e20 of the symmetric Dirichlet energy **against one equilateral triangle
   of average area**, not against the surface triangle (our T1f uses the surface triangle; noted, not changed).
   Their limitation: no guarantee in floats; one failure on a numerically flat target.
6. Heistermann 2023, appendix A: an arc of quantized length zero may have the empty embedding; moved arcs are
   embedded again by Dijkstra inside a disc region with face splits; the authors say the result is always valid
   but can be badly distorted, and that the embedding depends on the order of processing.
7. Myles 2014: zero quads are collapsed chain by chain; inside a chain each sub-quad's zero edge is collapsed
   before the sub-quad is merged into its neighbour across the long side, and that neighbour may be a zero quad
   of another chain. Proposition 4 needs every vertex to have extended valence 3 or more.
8. Finnendahl 2023: exact embeddings, but the border cannot be prescribed (confirms the register's "not usable").

## What we had done instead (from our own plan, addendum 7 of 2 Dec)
"The paper moves arcs one at a time ... and finds each new path by a shortest-path search. The reference does
the same thing from the other end: it moves triangles between cells, and the arcs are then wherever two cells
meet. My formulation". Z2 was to catch a wrong formulation. Z2 checks the layout (which cell meets which, at
which place); it does not see the shape of a wall on the surface. No line looked at shape until T1f.

## The fourth failure: why [M]
- **Zero walls are left with length.** After step Z, on the blade's 20 solves, 2,055 of 4,215 mapped cells
  have on their border at least one wall of layout length zero that is not held (a cut, a switch or a contracted
  stretch; 5,788 such walls counted from both sides, 832 of them cuts or switches). The paper has none: there
  they are points. Our contraction moves the other walls of the node and lets one wall "take over the stretch's
  path", and a cut or switch whose ends are no nodes is never seen by the contraction. The map then spreads a
  stretch's border vertices between two nodes in proportion to surface distance, zero walls included.
  (`why_zero_walls.py`.) Every failing cell looked at (blade 1, `closed` 4, `primitives` 2) has such walls,
  but so do most passing cells (blade 2,054; the four `closed` solves 140 of 179): necessary there, not enough.
- **The blade's cell exactly.** The squeezed piece (17 triangles of zero cell 138) has this outline: one inner
  edge of cell 141 (surface length 0.13), then 7 walls of the kept side (T-mesh edge 412, number 1, length 0.62)
  from a critical node, then an 11-wall switch of layout length zero (length 0.49) back to the start. The
  switch's two ends are not nodes. The chain "kept side, switch, kept side" is one side of cell 141 that runs
  out and back; the piece lies inside the bend.
- **Intervention, the paper's item 2 applied afterwards** (`trial_reroute.py`, in memory): after step Z as
  coded, every chain of walls between two nodes that has no held wall is replaced by the shortest path between
  its nodes through its two cells (over their inner edges and the chain's own walls, touching no other wall,
  leaving and reaching the nodes next to the chain's own wall); the triangles in between change cell; a wall
  with one cell on both sides that ends freely at a critical node is treated the same. Every solve of the three
  sets, split arm:

| | T1f as coded | T1f, trial | Highest energy as coded -> trial | Z1, Z2, T1, reviewer's reader under the trial |
|---|---|---|---|---|
| Blade (20) | 19 | **20** | 2.3e23 -> 1.2e11 | 20, 20, 20, 20 (as coded: the same) |
| `primitives` (204) | 190 | **204** | 1.0e22 -> 9.1e10 | 204, 204, 204, 204 (the same) |
| `closed` (422; 421 mapped) | 417 | **421** | 7.6e29 -> 7.5e15 | 420, 421, 421, 421 (the same; the two solves that fail Z1 are the two that fail it as coded) |

  Chains replaced: blade 2,300, `primitives` 10,613, `closed` 8,708 (8 of them slits); triangles that changed
  cell: 31,816 of 435,646, 268,574 of 4.4 million, 566,505 of 2.8 million. Chains left alone because one cell
  is on both sides and neither end is free: 0, 12, 276. No chain failed to be replaced.
- **The narrower variant, nearer to the paper** (`--zero-only`: only chains that hold a wall of layout length
  zero): blade 20 of 20, `closed` 421 of 421 (highest 5.4e16), but `primitives` only 199 of 204: five of the
  six `prim_cone` solves at t5000 still fail (4 triangles each, 1e22). There the squeezed triangles
  lie against a kept side that holds no zero wall: the far side of a 0 x 20 strip, itself a path with corners.
- **First version of the trial was wrong** and is corrected: without the rule at the two nodes, one `closed`
  solve got a path that came round another wall ending at the node, and two cells no longer fitted their
  rectangles (Z1 and the reviewer's reader both caught it). Reported because it shows what the lines catch.
- **What S4 and P4 were about** [I]: Floater's condition (no inner edge with both ends on one straight side) is
  what P4 repairs after the fact, by a midpoint. A chain that is a shortest path has no such edge between two of
  its own vertices unless the edge is longer than the path, so most of P4's work disappears: not measured.

So the fourth failure is ours, not the papers': the paper re-embeds by shortest paths and we chose to move
triangles instead (addendum 7), which keeps every old path and lets sides fold back; Tutte's map then squeezes
what is inside the fold exponentially, as Shen 2019 says it does. What we missed on 3 Dec and again today in
addendum 11 was to connect those two statements; I blamed P4's rounds.

## The fifth failure: why
- [M] `closed`, `ellipsoid_0.4_0.003/fast-t150/u4`: 14 of 22 orders of handling the zero cells pass; a run
  passes exactly when cell 54 is handled before cell 34 (`trial_order.py --watch 34,35,54`).
- [M] At the stop (`why_stuck.py`): strip 54 (0 x 4) has 12 zero walls on its border in 4 runs, holding T-mesh
  edges 101, 116, 117, 118 / 98, 99 / 52 / 99. Its own end edge 99 is in two runs; the other edges came with
  strips handed into it earlier.
- [R] In the paper this state cannot arise: a zero cell is collapsed after its zero arcs, so its ends are
  points when it is merged (item 3; Myles 2014 does the same inside a chain, item 7).
- [M] The paper's order on that solve, as far as our code can go (`trial_order.py --arcs-first`): all 48
  stretches of length zero contract before any zero cell is handled, none is stuck, and 0 of 82 zero walls is
  left (with the walls of a contracted stretch taking the T-mesh edge of the wall that took them over). The
  first zero cell is then stuck in our strip reader, which finds a strip's ends by their zero walls. So the
  order of the paper is possible there, and whether it removes the failure is **not shown**: it needs a reader
  for strips whose ends are points.
So the fifth failure is also ours: step Z handles zero cells before zero arcs, the reverse of the paper
(addendum 11 said so and left it). The order "54 before 34" is how it shows, not the cause.

## What this means for the plan (proposal only, nothing written into it)
1. Fourth: re-embed chains as shortest paths, as the paper does. Open choices, each with a cost:
   - All chains (measured: fixes all 645 mapped solves) or only chains with a zero wall (nearer to the paper,
     moves about a quarter as many triangles on the blade, does not fix `prim_cone`).
   - Chains with a held wall are never touched, so a marked line that folds back keeps its pocket. Not seen in
     645 solves, not excluded.
   - Shortest paths are not field-aligned. All chains moves 7 % (blade), 6 % (`primitives`) and 20 %
     (`closed`) of the triangles to another cell. What that does to the final quads is unknown: steps S, O, X
     do not exist yet, so nothing measures it.
   - It is a repair after step Z, not the paper's operators; as long as cuts, switches and stretches keep
     their paths it has to stay.
2. Fifth: either the small rule "the receiving zero cell first" (rests on one solve), or the paper's order
   (zero arcs first, then cells with point ends), which needs the strip reader rewritten and would also remove
   end claims (S3) and the reading of ends (R1's two fix rounds). The second is the larger change and the one
   the paper proves to terminate (appendix A.3); ours has no such proof.
3. T1f's reference triangle differs from Shen's (item 5). Not a reason to change a line after its result; a
   reason to say in the plan which one is meant.

## What would falsify this
- A solve where the floor fails with every unheld chain a shortest path (the trial, any set, any arm).
- A cell that fails the floor with no fold in its sides: a thin part more than a few steps from a side that is
  itself a shortest path.
- A stuck order with 54 before 34, or the paper's order stuck on a collapsible stretch on any solve.

## What I did not re-check
- The trial on the snap and mix10 arms; the trial under the gate's damage controls.
- Whether re-embedding makes P4 unnecessary; how many inner edges with both ends on one side are left.
- The quality of the maps beyond the highest energy (no distribution compared).
- No fresh reviewer has tried to disprove the trial's result.
- Shen 2019's appendix and Myles 2014's supplement (the proofs) were not read.
