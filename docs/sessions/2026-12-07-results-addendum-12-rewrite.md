# 2026-12-07: results of addendum 12 (step Z rewritten in the paper's order; the floor's reference)

Experiment branch `exp/guide-ring-cycles`, no PR. Asked (Kajetan, 08:07): "Do the rewrite. About the floor
reference, if it doesnt make a significant difference, stick to ours, if it can result in some unexpected
consequences later on, do the paper version instead. Whats our state after the rewrite?" Plan: addendum 12 in
`2026-12-02-plan-part-d-realization.md`, committed before any code (`e774fe3a`). Code frozen for the test at
`507c4a72`; fix round 1 `fac87186`. Labels: [M] measured, [C] checked by a second route, [I] inferred.

Read for this: Lyon 2019 section 6.1 once more, from the text file of 1 Dec (the PDF pages were viewed yesterday).
Nothing else was opened today.

## State after the rewrite (commit `fac87186`, every solve, split arm; the blade also on snap and mix10) [M]
| Line | Blade (20) | `primitives` (204) | `closed` (422) |
|---|---|---|---|
| Stuck | 0 | 0 | 1 |
| Z1 (marked walls kept, cells sound) | 20 | 204 | 420 |
| Z2 (reading equals the layout), of those read | 20 of 20 | 204 of 204 | 421 of 421 |
| Z4 (no wall of length zero left that is not held), new | 19 | 204 | 421 |
| T1 (no map triangle of area zero or less) | 20 of 20 | 204 of 204 | 421 of 421 |
| T1s (floor, Shen 2019's reference: now the line) | 20 of 20 | 204 of 204 | 419 of 421 |
| T1f (floor, our reference: reported) | 20 of 20 | 204 of 204 | 419 of 421 |
| Before the rewrite (`5cd10a1d`): T1f and T1s alike | 19 of 20 | 190 of 204 | 417 of 421 |
| Line G for Z1, Z2, T1 | holds | holds | holds |
| Highest energy (our reference), before -> now | 2.3e23 -> 5.8e11 | 1.0e22 -> 4.7e10 | 7.6e29 -> 8.8e23 |
| Map triangles, before -> now | 435,646 -> 459,908 | 4,448,994 -> 4,561,386 | 2,812,032 -> 2,880,356 |
| Inner edges P4 has to split, before -> now | 1,620 -> 78 | 5,631 -> 278 | 5,680 -> 335 |

Sources: `tmesh_runs.py run` and `summary` (new; the same calls as `tmesh_zero.py --map --runs` and
`tmesh_floor.py --runs`, one line per solve, resumable); the blade also under the whole gate, member by member
(17 members; snap and mix10 give the same counts for stuck, Z1, Z2, T1, Z4 as split; Z3 unchanged; the
reviewer's reader passes; the reviewer's mutations unchanged). Line G is against `tmesh_zero.py --runs` logs of
`5cd10a1d` (public sets) and the blade's gate manifest of that commit.
- The two `closed` solves that fail Z1 are the two that failed it before: the stuck one, and
  `ellipsoid_0.15_0.003/quality-t150/u2` (one held wall lost where both sides of one unit are held, by rule R2).
- Z4 on the blade: `quality-t692/u5` keeps 4 walls of length zero that are not held. They join a held wall of
  length zero to its node; while the held wall stays (the standing decision on marked pieces) they cannot become
  a point. Not a defect, and not relabelled to make the line pass.
- **The floor is better but not closed.** The 19 solves that failed it before all pass (blade 1, `primitives`
  14, `closed` 4). Two `closed` solves that passed before fail now: `ellipsoid_0.15_0.003/quality-t2000/u4` and
  `u5` (24 triangles by T1s). So line G fails for the floor on those two.
- **The fifth failure is still there** (`ellipsoid_0.4_0.003/fast-t150/u4`, now "a strip whose ends are not two
  points").

## What the rewrite is (as coded)
Order: cells of size zero both ways (R4, unchanged); then every stretch of length zero between two nodes is
contracted; then the strips by index, each followed by the contraction of its cuts. A contracted stretch and a
cut or switch take the T-mesh edge of the wall they continue, and the moved node's places and pin go to the node
it was moved onto (N2). Every chain an operator touched, without a held wall and not on the mesh's border, is
laid again as the shortest path through its two cells (N3). A strip is read from its two end points (N4).
Gone from the code: the reading of a strip's ends by their zero walls (R1's two fix rounds), spurs (R3), end
claims (S3; N5 in their place).

Decided while developing on the twelve fixtures, before the test run, and not in the addendum's words:
- A strip that closes on itself (a ring one unit long round the torus) has one vertex as both ends; the border's
  two passages through it are the two ends, and heights are kept by position along the side.
- Where a held wall of length zero leaves a second pinned vertex beside a strip's end, the end is the node.
- When a zero run is absorbed (N2), its near end's pin goes to its far end, as for a moved node.
- A contracted stretch that holds a held wall is not relabelled at all (the reason Z4 can fail, above).
- `damage.py` counts contractions inside the run (the old order no longer exists); `d_strips.py` passes the new
  third value of `held_units` through.

## The test runs, each reported once
First run, `507c4a72`: blade (whole gate) as in the table; `primitives` all lines 204 of 204; `closed` stuck 2,
Z1 418, Z2 and T1 419 of 419, and **line G failed on two solves** (both tori). Two code defects, fix round 1:
- F1. A vertex whose height is known (the end of a wall of length zero) was offered as a free place for a cut's
  end. Before N2 such a vertex still had its pin and was skipped; with the pin dropped it was taken, and the cut
  ended at the wrong layout point (`torus_0.1/fast-t150/u5`: two cells whose nodes did not fit their rectangle).
- F2. A T-mesh edge whose two ends are one vertex could not be read when it has nodes on it
  (`torus_0.03/fast-t500/u4`). It is now read in the one way that keeps its places in order, and if two ways do,
  in the way whose ends are layout points of the strip.
Second run, `fac87186`: the table above. The blade's 17 gate members are identical to the first run. No second
fix round was used.

Comparison arm declared in the addendum (`--reembed all`: N3 for every chain without a held wall at the end),
split arm: all three sets give the same counts as the rule arm for every line (floor 20 of 20, 204 of 204 and
419 of 421, the same two solves failing). So laying every chain again does not help where the rule arm fails.

## The floor's reference: decided by the rule of the addendum [M]
Both tests on every map triangle, before the rewrite (`5cd10a1d`):
| | Fail T1f (ours) | Fail T1s (Shen's) | Fail T1s, pass T1f | Fail T1f, pass T1s | Solves failing, T1f / T1s |
|---|---|---|---|---|---|
| Blade | 12 | 11 | 0 | 1 | 1 / 1 |
| `primitives` | 33 | 66 | **33** | 0 | 14 / 14 |
| `closed` | 49 | 69 | **20** | 0 | 4 / 4 |
After the rewrite: `closed` 16 and 24, 8 that fail T1s and pass T1f; none elsewhere.
There are triangles that Shen's test fails and ours passes, so ours can pass a triangle too thin for floats. By
the rule written beforehand the line is now T1s; T1f stays as a reported measure of distortion. The gate's floor
member has T1s as a hard rule (`research_gate.py`). On these sets the two tests always agree on which solves
fail; they differ in how many triangles.

## Why two `closed` solves fail the floor now [M]
`ellipsoid_0.15_0.003/quality-t2000/u4`, cell 36 (4 x 2): its side 1 is two chains that meet at the critical
node 1469 at an angle of 15.5 degrees on the surface (each chain 0.025 long and straight; their far ends 0.0068
apart). In the layout that node lies in the middle of a straight side. The 40 triangles between the two chains
came from zero cells 27 and 28 (7 x 0). Exact solve: 0 triangles folded, the same 7 above 1e20; heights fall
about tenfold per step, to 7e-13 at step 12. [I] A corner of 15.5 degrees opened to 180 scales heights near the
tip like the distance to the power 180 / 15.5, about 12, for any map of Tutte's kind.
The quantizer put a critical node at distance zero from that side's node; critical nodes do not move, so the
cell's side has to reach it (0.025 away), and N3 then lays both chains as shortest paths from corners that lie
close together, which makes the corner as sharp as it can be. Before the rewrite the same layout was reached
with wider paths and passed. So this is N3's doing, and no choice of chains repairs it (the comparison arm fails
on the same two solves). What repairs it is in step T, not in step Z (Shen 2019's collapse and re-insertion, R9
part 2 of addendum 10), or an exact evaluation downstream.

## Why the fifth failure is still there, and what I had wrong [M]
Yesterday I inferred that the paper's order would remove it. It does not. `trial_order.py` on the rewritten
code: 14 of 22 orders pass, exactly those that handle cell 54 before cell 34, as before the rewrite.
What it is: zero strip 34 lies between two consecutive edges of strip 54's own side (edges 96 and 97, round the
critical node 65, which has one wall). Once 34 is handed into 54, edge 96 has cell 54 on both sides, and 54's
side runs 186 (height 4), 147 (height 2), 65 (height 1), 147 (height 0): it passes vertex 147 twice. The layout
itself glues two units of one cell's side to each other there; that is a property of the quantizer's numbers,
which the certificate accepts.
In the paper the T-mesh keeps its cells and only their embedding changes, so a collapsed zero cell is never
merged into its neighbour and the question does not arise. In our formulation (addendum 7) the triangles change
cell and the walls are where two cells meet, so a strip handed into the strip that surrounds it leaves a slit.
[I] A rule "a zero strip is handled after every zero strip it would be handed into" would pass this solve (the
14 passing orders are its instances); it is not written and not run.

## Costs and side effects
- More refinement: where a path does not exist, Q6 splits every inner edge of the region. On the twelve fixtures
  the `closed` meshes grow from 30,574 to 44,454 map triangles; on the whole sets by 5.6 %, 2.5 % and 2.4 %.
- N3 moves triangles between cells: blade 37,592 of 459,908 (2,903 chains), `primitives` 279,904 (11,223),
  `closed` 505,277 (10,286). Nothing measures what that does to the final quads (steps S, O, X do not exist).
- The control "one carried wall whose triangles keep their cell" is caught on 5 of 6 `closed` fixtures (was 6
  of 6). [C] On the sixth the damaged run ends in another valid result: the reviewer's own reader passes it,
  Z1 holds in full, the map has no folded triangle and the quantizer's quad count; 47 triangles are in other
  cells than in the undamaged result. The later steps undo the damage there. On the blade 3 of 3 are caught.
- The reviewer's mutation "a wall bulged onto a node" finds a place to act on 2 `primitives` fixtures (was 4);
  both are caught.

## Not done
- `primitives` and `closed` on the snap and mix10 arms, Z3 and the reviewers' checkers on the whole public sets,
  and the whole-set manifests (`gate/expected-primitives.json`, `expected-closed.json`, still of `80acd186`).
  The machine restarted twice during the runs; the whole gate on the public sets did not fit in the day.
- No rule for the fifth failure; no repair in step T for the floor.
- No fresh reviewer has seen the rewrite. The reviewer's reader and my damage controls ran; the damage control
  had to be adapted to the new order by me, which is the author touching his own control.
- A proof that the rewritten step Z always ends: none. The paper's proof (appendix A.3) is for its operators on
  a T-mesh that keeps its cells; ours merges cells.

## What would falsify this
- A solve of any set that held Z1, Z2 or T1 at `5cd10a1d` and fails it at `fac87186` on the split arm (none in
  646); on the snap or mix10 arm of the public sets this was not run.
- A floor failure with no sharp corner at a critical node and no held chain beside it.
- A passing order of the stuck solve with cell 34 before 54.
- A triangle that fails T1f and passes T1s after the rewrite (none; before it, one on the blade).

## What I did not re-check
- The second failing `closed` solve (`u5`) was not looked at; I assume the same cause as `u4`.
- "About tenfold per step" and the power 12 are read off one cell.
- Whether the 4 zero walls left on the blade solve are the only way Z4 can fail.
